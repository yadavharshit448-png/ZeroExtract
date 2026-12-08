"""ZIP and ZIP64 reverse extractor with lockstep tail truncation.

Extracts archive entries strictly in descending order of physical header offsets
(tail to head), freeing disk space incrementally via ReverseTruncator.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
import io
import logging
import os
import secrets
from pathlib import Path
import struct
import sys
import threading
from typing import Any, BinaryIO, Callable, Mapping, Optional
import zlib

from zeroextract.fs.sparse import SparseError, SparsePuncher
from zeroextract.fs.truncator import ReverseTruncator, TruncateError
from zeroextract.safety.journal import TransactionJournal, durable_replace, sync_parent, sync_file
from zeroextract.safety.publish import publish_new_file
from zeroextract.safety.paths import collision_key

logger = logging.getLogger(__name__)

# ZIP Signatures
SIG_EOCD = b"PK\x05\x06"  # 0x06054b50
SIG_ZIP64_LOCATOR = b"PK\x06\x07"  # 0x07064b50
SIG_ZIP64_EOCD = b"PK\x06\x06"  # 0x06064b50
SIG_CDFH = b"PK\x01\x02"  # 0x02014b50
SIG_LFH = b"PK\x03\x04"  # 0x04034b50

# Binary Struct Formats (little-endian)
STRUCT_EOCD = "<4s4H2IH"  # 22 bytes
STRUCT_ZIP64_LOCATOR = "<4sIQI"  # 20 bytes
STRUCT_ZIP64_EOCD = "<4sQ2H2I4Q"  # 56 bytes
STRUCT_CDFH = "<4s6H3I5H2I"  # 46 bytes
STRUCT_LFH = "<4s5H3I2H"  # 30 bytes


class ZipFormatError(Exception):
    """Base exception for ZIP parsing and reverse extraction errors."""


class BadZipSignatureError(ZipFormatError):
    """Raised when EOCD, LFH, or CDFH signatures are missing or invalid."""


class CorruptArchiveError(ZipFormatError, ValueError):
    """Raised when archive data is truncated or header structures are corrupted."""


class ChecksumError(ZipFormatError, ValueError):
    """Raised when decompressed CRC32 does not match Central Directory CRC32."""


class UnsupportedCompressionError(ZipFormatError):
    """Raised when an entry uses a compression method other than 0 (STORE) or 8 (DEFLATE)."""


class PathTraversalError(ZipFormatError):
    """Raised when an entry attempts directory traversal outside output_dir."""


@dataclass
class ZipEntry:
    """Metadata representing a single member within a ZIP Central Directory."""

    filename: str
    compression_method: int
    compressed_size: int
    uncompressed_size: int
    crc32: int
    local_header_offset: int
    is_dir: bool = False
    flag_bits: int = 0
    mod_time: int = 0
    mod_date: int = 0
    external_attr: int = 0


def _dos_to_timestamp(dos_date: int, dos_time: int) -> float:
    """Converts MS-DOS date and time integers to a Unix timestamp."""
    year = ((dos_date >> 9) & 0x7F) + 1980
    month = max(1, min(12, (dos_date >> 5) & 0x0F))
    day = max(1, min(31, dos_date & 0x1F))
    hour = min(23, (dos_time >> 11) & 0x1F)
    minute = min(59, (dos_time >> 5) & 0x3F)
    second = min(59, (dos_time & 0x1F) * 2)
    try:
        dt = datetime.datetime(year, month, day, hour, minute, second)
        return dt.timestamp()
    except Exception:
        return 0.0


def _sanitize_path(
    filename: str,
    output_dir: Path,
    *,
    resolved_out: Path | None = None,
    parent_cache: dict[Path, Path] | None = None,
    out_exists: bool = True,
) -> Path:
    """Sanitizes filename against Zip Slip directory traversal vulnerabilities."""
    cleaned = filename.replace("\\", "/").lstrip("/")
    parts = [p for p in cleaned.split("/") if p and p != "."]
    if any(p == ".." or ":" in p for p in parts):
        raise PathTraversalError(f"Directory traversal detected in ZIP entry: '{filename}'")

    target = output_dir.joinpath(*parts) if parts else output_dir
    out_resolved = resolved_out if resolved_out is not None else output_dir.resolve()

    if parent_cache is not None and parts:
        parent = target.parent
        cached = parent_cache.get(parent)
        if cached is None:
            cached = parent.resolve()
            try:
                cached.relative_to(out_resolved)
            except ValueError:
                raise PathTraversalError(f"Target path '{cached}' escapes output root '{out_resolved}'")
            parent_cache[parent] = cached
        if out_exists and os.path.lexists(target):
            target_resolved = target.resolve()
            try:
                target_resolved.relative_to(out_resolved)
            except ValueError:
                raise PathTraversalError(f"Target path '{target_resolved}' escapes output root '{out_resolved}'")
        return target

    target_resolved = target.resolve()
    try:
        target_resolved.relative_to(out_resolved)
    except ValueError:
        raise PathTraversalError(f"Target path '{target_resolved}' escapes output root '{out_resolved}'")

    return target



def verify_extracted_output(
    target: Path,
    expected_size: int,
    expected_crc32: int,
    *,
    is_dir: bool = False,
    check_crc: bool = True,
) -> bool:
    """Verifies that an existing output path matches expected type, size, and CRC32."""
    if target.is_symlink():
        return False
    if is_dir:
        return target.exists() and target.is_dir()
    if not target.exists() or not target.is_file():
        return False
    try:
        st = target.stat()
    except OSError:
        return False
    if st.st_nlink != 1 or st.st_size != expected_size:
        return False
    if not check_crc:
        return True
    running_crc = 0
    try:
        with open(target, "rb") as fh:
            while chunk := fh.read(1024 * 1024):
                running_crc = zlib.crc32(chunk, running_crc)
    except OSError:
        return False
    return (running_crc & 0xFFFFFFFF) == (expected_crc32 & 0xFFFFFFFF)


def entry_has_intact_payload(arch_file: BinaryIO, entry: ZipEntry, archive_size: int) -> bool:
    """Checks whether a ZIP entry's LFH and compressed payload still exist intact in the archive."""
    if entry.local_header_offset < 0 or entry.local_header_offset + 30 > archive_size:
        return False
    try:
        arch_file.seek(entry.local_header_offset)
        lfh_buf = _read_exact(arch_file, 30)
        if len(lfh_buf) < 30 or not lfh_buf.startswith(SIG_LFH):
            return False
        lfh = struct.unpack(STRUCT_LFH, lfh_buf)
        data_offset = entry.local_header_offset + 30 + lfh[9] + lfh[10]
        return data_offset + entry.compressed_size <= archive_size
    except OSError:
        return False


def _fast_collision_key(path: Path, resolved_parent: Path | None, *, check_disk: bool = True) -> str:
    """Return normalized collision key without redundant ancestor resolve() calls."""
    if check_disk and os.path.lexists(path):
        return collision_key(path)
    if resolved_parent is not None:
        return collision_key(resolved_parent / path.name)
    return collision_key(path)


def validate_zip_output_collisions(
    entries: list[ZipEntry],
    out_root: Path,
    *,
    archive_path: str | os.PathLike | None = None,
    journal_path: str | os.PathLike | None = None,
) -> None:
    """Rejects duplicate destination targets, staging collisions, and parent-file conflicts."""
    out_exists = os.path.lexists(out_root)
    resolved_out = out_root.resolve()
    parent_cache: dict[Path, Path] = {out_root: resolved_out, resolved_out: resolved_out}
    parent_key_cache: dict[Path, str] = {}
    seen_paths: set[str] = set()
    if archive_path is not None:
        seen_paths.add(collision_key(Path(archive_path)))
    if journal_path is not None:
        seen_paths.add(collision_key(Path(journal_path)))

    file_dests: set[str] = set()
    resolved_dests: list[Path] = []
    for entry in entries:
        dest = _sanitize_path(
            entry.filename,
            out_root,
            resolved_out=resolved_out,
            parent_cache=parent_cache,
            out_exists=out_exists,
        )
        res_parent = parent_cache.get(dest.parent)
        dkey = _fast_collision_key(dest, res_parent, check_disk=out_exists)
        if dkey in seen_paths:
            raise FileExistsError(f"Output collision: {dest}")
        seen_paths.add(dkey)
        resolved_dests.append(dest)
        if not entry.is_dir:
            file_dests.add(dkey)
            stage = dest.with_name(dest.name + ".unpack_part")
            skey = _fast_collision_key(stage, res_parent, check_disk=out_exists)
            if skey in seen_paths:
                raise FileExistsError(f"Output collision: {stage}")
            seen_paths.add(skey)

    if not file_dests:
        return
    for entry, dest in zip(entries, resolved_dests):
        parent = dest.parent
        while parent != out_root and parent != resolved_out:
            pkey = parent_key_cache.get(parent)
            if pkey is None:
                pkey = _fast_collision_key(parent, parent_cache.get(parent.parent), check_disk=out_exists)
                parent_key_cache[parent] = pkey
            if pkey in file_dests:
                raise FileExistsError(f"Output path collides with parent file: {entry.filename}")
            next_parent = parent.parent
            if next_parent == parent:
                break
            parent = next_parent


def _read_exact(f: BinaryIO, length: int) -> bytes:
    """Reads up to length bytes cleanly across buffered or unbuffered FileIO streams."""
    buf = f.read(length)
    if len(buf) == length or len(buf) == 0:
        return buf
    parts = [buf]
    rem = length - len(buf)
    while rem > 0:
        more = f.read(rem)
        if not more:
            break
        parts.append(more)
        rem -= len(more)
    return b"".join(parts)


class _ZipCryptoDecrypter:
    """Streaming PKWARE traditional ZipCrypto decrypter."""

    def __init__(self, password: bytes) -> None:
        self.key0 = 0x12345678
        self.key1 = 0x23456789
        self.key2 = 0x34567890
        for byte in password:
            self._update_keys(byte)

    def _update_keys(self, c: int) -> None:
        self.key0 = (~zlib.crc32(bytes([c]), ~self.key0)) & 0xFFFFFFFF
        self.key1 = ((self.key1 + (self.key0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        self.key2 = (~zlib.crc32(bytes([(self.key1 >> 24) & 0xFF]), ~self.key2)) & 0xFFFFFFFF

    def decrypt(self, data: bytes) -> bytes:
        out = bytearray(len(data))
        for i, enc_byte in enumerate(data):
            temp = (self.key2 | 2) & 0xFFFF
            dec_byte = enc_byte ^ (((temp * (temp ^ 1)) >> 8) & 0xFF)
            self._update_keys(dec_byte)
            out[i] = dec_byte
        return bytes(out)


class ZipReverseExtractor:
    """Central Directory caching and tail-to-head reverse extractor with lockstep truncation."""

    DEFAULT_CHUNK_SIZE: int = 1024 * 1024  # 1 MB
    SPARSE_CLUSTER_SIZE: int = 65536  # 64 KB NTFS sparse cluster boundary
    DEFAULT_SPARSE_THRESHOLD: int = 2 * 1024 * 1024  # 2 MB minimum compressed stream for intra-entry punching

    def __init__(
        self,
        archive_path: str | os.PathLike | None = None,
        reclaimer: Any = None,
        truncator: ReverseTruncator | None = None,
        puncher: SparsePuncher | None = None,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        entries: list[ZipEntry] | None = None,
        enable_intra_entry_sparse: bool = False,
        sparse_punch_threshold: int = DEFAULT_SPARSE_THRESHOLD,
        password: str | None = None,
    ) -> None:
        self.archive_path = os.fspath(archive_path) if archive_path is not None else None
        self.password = password
        if truncator is not None:
            self.truncator = truncator
        elif reclaimer is not None and hasattr(reclaimer, "truncator"):
            self.truncator = reclaimer.truncator
        else:
            self.truncator = ReverseTruncator()
        if puncher is not None:
            self.puncher = puncher
        elif reclaimer is not None and hasattr(reclaimer, "sparse"):
            self.puncher = reclaimer.sparse
        else:
            self.puncher = SparsePuncher()
        self.chunk_size = max(65536, chunk_size)
        self._entries: list[ZipEntry] | None = entries
        self.enable_intra_entry_sparse = enable_intra_entry_sparse
        self.sparse_punch_threshold = sparse_punch_threshold

    def scan_central_directory(self, archive_path: str | os.PathLike | None = None) -> list[ZipEntry]:
        """Parses EOCD / Zip64 EOCD and returns entries sorted descending by local_header_offset."""
        path = archive_path or self.archive_path
        if path is None:
            raise ValueError("archive_path must be specified")

        path = os.fspath(path)
        file_size = os.path.getsize(path)
        if file_size < 22:
            raise CorruptArchiveError(f"File too small to be a valid ZIP archive ({file_size} bytes)")

        with open(path, "rb") as f:
            eocd_pos, eocd_tuple = self._find_eocd(f, file_size)
            (
                _,
                disk_num,
                cd_disk_num,
                disk_entries,
                total_entries,
                cd_size,
                cd_offset,
                comment_len,
            ) = eocd_tuple

            is_zip64, zip64_tuple = self._check_zip64(f, eocd_pos)
            if is_zip64 and zip64_tuple is not None:
                (
                    _,
                    z64_rec_size,
                    z64_ver_made,
                    z64_ver_need,
                    z64_disk_num,
                    z64_cd_disk,
                    z64_disk_entries,
                    z64_total_entries,
                    z64_cd_size,
                    z64_cd_offset,
                ) = zip64_tuple
                total_entries = z64_total_entries
                cd_size = z64_cd_size
                cd_offset = z64_cd_offset

            # SFX stub offset detection
            # Standard ZIP layout: Central Directory starts at eocd_pos - cd_size
            # (or before zip64 locator/eocd if zip64)
            if is_zip64:
                expected_cd_end = eocd_pos - 20 - (56 + (z64_rec_size - 44))
            else:
                expected_cd_end = eocd_pos

            sfx_offset = expected_cd_end - (cd_offset + cd_size)
            if sfx_offset < 0:
                sfx_offset = 0

            actual_cd_offset = cd_offset + sfx_offset
            self._entries = self._parse_central_directory(f, actual_cd_offset, cd_size, total_entries, sfx_offset)

        # Sort entries strictly descending by physical local_header_offset (tail to head)
        self._entries.sort(key=lambda e: e.local_header_offset, reverse=True)
        return self._entries

    def _find_eocd(self, f: BinaryIO, file_size: int) -> tuple[int, tuple]:
        """Scans backwards to locate and unpack the End of Central Directory record."""
        read_len = min(file_size, 65535 + 22)
        f.seek(file_size - read_len)
        buffer = f.read(read_len)

        # Scan backwards for EOCD signature PK\x05\x06
        candidate_pos = -1
        idx = len(buffer) - 22
        while idx >= 0:
            found = buffer.rfind(SIG_EOCD, 0, idx + 4)
            if found == -1:
                break
            if found + 22 <= len(buffer):
                comment_len = struct.unpack_from("<H", buffer, found + 20)[0]
                if found + 22 + comment_len == len(buffer):
                    # Exact comment length match
                    candidate_pos = found
                    break
                if candidate_pos == -1 and found + 22 + comment_len <= len(buffer):
                    candidate_pos = found
            idx = found - 1

        if candidate_pos == -1:
            raise CorruptArchiveError("End of Central Directory (EOCD) signature not found")

        abs_eocd_pos = file_size - read_len + candidate_pos
        eocd_tuple = struct.unpack_from(STRUCT_EOCD, buffer, candidate_pos)
        return abs_eocd_pos, eocd_tuple

    def _check_zip64(self, f: BinaryIO, eocd_pos: int) -> tuple[bool, Optional[tuple]]:
        """Checks for ZIP64 EOCD Locator and Record preceding the standard EOCD."""
        if eocd_pos < 20:
            return False, None

        f.seek(eocd_pos - 20)
        loc_buf = f.read(20)
        if len(loc_buf) < 20 or not loc_buf.startswith(SIG_ZIP64_LOCATOR):
            return False, None

        _, disk_with_z64_eocd, z64_eocd_offset, total_disks = struct.unpack(STRUCT_ZIP64_LOCATOR, loc_buf)
        f.seek(z64_eocd_offset)
        rec_hdr = f.read(56)
        if len(rec_hdr) < 56 or not rec_hdr.startswith(SIG_ZIP64_EOCD):
            return False, None

        z64_tuple = struct.unpack(STRUCT_ZIP64_EOCD, rec_hdr)
        return True, z64_tuple

    def _parse_central_directory(
        self,
        f: BinaryIO,
        cd_offset: int,
        cd_size: int,
        total_entries: int,
        sfx_offset: int,
    ) -> list[ZipEntry]:
        """Parses all CDFH records and resolves ZIP64 extra fields."""
        f.seek(cd_offset)
        cd_bytes = f.read(cd_size)
        ptr = 0
        entries: list[ZipEntry] = []

        while ptr < len(cd_bytes) and len(entries) < total_entries:
            if ptr + 46 > len(cd_bytes):
                break
            if cd_bytes[ptr : ptr + 4] != SIG_CDFH:
                break

            cdfh = struct.unpack_from(STRUCT_CDFH, cd_bytes, ptr)
            (
                _,
                ver_made,
                ver_need,
                flag_bits,
                method,
                mod_time,
                mod_date,
                crc32,
                comp_size,
                uncomp_size,
                fn_len,
                extra_len,
                comment_len,
                disk_start,
                int_attr,
                ext_attr,
                local_header_offset,
            ) = cdfh

            ptr += 46
            fn_bytes = cd_bytes[ptr : ptr + fn_len]
            ptr += fn_len

            # Filename decoding: UTF-8 if bit 11 set or valid UTF-8
            if flag_bits & 0x0800:
                filename = fn_bytes.decode("utf-8", errors="replace")
            else:
                try:
                    filename = fn_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    filename = fn_bytes.decode("cp437", errors="replace")

            extra_bytes = cd_bytes[ptr : ptr + extra_len]
            ptr += extra_len
            ptr += comment_len  # Skip comment bytes

            # Parse ZIP64 extra field (Header ID 0x0001)
            uncomp_size, comp_size, local_header_offset = self._parse_zip64_extra(
                extra_bytes, uncomp_size, comp_size, local_header_offset
            )

            # Apply SFX offset adjustment to local_header_offset
            local_header_offset += sfx_offset

            # Directory identification: trailing slash or DOS directory attribute (0x10)
            is_dir = filename.endswith("/") or bool(ext_attr & 0x10)

            entries.append(
                ZipEntry(
                    filename=filename,
                    compression_method=method,
                    compressed_size=comp_size,
                    uncompressed_size=uncomp_size,
                    crc32=crc32,
                    local_header_offset=local_header_offset,
                    is_dir=is_dir,
                    flag_bits=flag_bits,
                    mod_time=mod_time,
                    mod_date=mod_date,
                    external_attr=ext_attr,
                )
            )

        return entries

    def _parse_zip64_extra(
        self,
        extra_bytes: bytes,
        uncomp_size: int,
        comp_size: int,
        offset: int,
    ) -> tuple[int, int, int]:
        """Resolves 64-bit sizes and offsets from ZIP64 extra field (0x0001)."""
        idx = 0
        while idx + 4 <= len(extra_bytes):
            header_id, data_len = struct.unpack_from("<HH", extra_bytes, idx)
            idx += 4
            if header_id == 0x0001:
                field_ptr = idx
                end_ptr = min(idx + data_len, len(extra_bytes))
                if uncomp_size == 0xFFFFFFFF and field_ptr + 8 <= end_ptr:
                    uncomp_size = struct.unpack_from("<Q", extra_bytes, field_ptr)[0]
                    field_ptr += 8
                if comp_size == 0xFFFFFFFF and field_ptr + 8 <= end_ptr:
                    comp_size = struct.unpack_from("<Q", extra_bytes, field_ptr)[0]
                    field_ptr += 8
                if offset == 0xFFFFFFFF and field_ptr + 8 <= end_ptr:
                    offset = struct.unpack_from("<Q", extra_bytes, field_ptr)[0]
                    field_ptr += 8
                break
            idx += data_len

        return uncomp_size, comp_size, offset

    def _parse_zip64_lfh_extra(
        self,
        extra_bytes: bytes,
        uncomp_size: int,
        comp_size: int,
    ) -> tuple[int, int]:
        """Resolves 64-bit sizes from a Local File Header ZIP64 extra field (0x0001)."""
        idx = 0
        while idx + 4 <= len(extra_bytes):
            header_id, data_len = struct.unpack_from("<HH", extra_bytes, idx)
            idx += 4
            if header_id == 0x0001:
                field_ptr = idx
                end_ptr = min(idx + data_len, len(extra_bytes))
                if uncomp_size == 0xFFFFFFFF and field_ptr + 8 <= end_ptr:
                    uncomp_size = struct.unpack_from("<Q", extra_bytes, field_ptr)[0]
                    field_ptr += 8
                if comp_size == 0xFFFFFFFF and field_ptr + 8 <= end_ptr:
                    comp_size = struct.unpack_from("<Q", extra_bytes, field_ptr)[0]
                    field_ptr += 8
                break
            idx += data_len
        return uncomp_size, comp_size

    def scan_local_headers_for_recovery(self) -> list[ZipEntry]:
        """Scans and validates Local File Headers sequentially for EOCD-less ZIP recovery.

        Validates every header, boundary, uncompressed size, and CRC32 in memory
        before returning entries sorted descending by local_header_offset.
        Rejects encrypted entries, data-descriptor (bit 3) layouts, unsupported
        compression methods, and mid-entry truncations.
        """
        if self.archive_path is None:
            raise ValueError("archive_path must be specified")

        entries: list[ZipEntry] = []
        with open(self.archive_path, "rb") as f:
            f.seek(0, io.SEEK_END)
            archive_size = f.tell()
            if archive_size < 30:
                raise CorruptArchiveError("Archive too small to contain a valid Local File Header.")

            f.seek(0)
            first_sig = f.read(4)
            if first_sig != SIG_LFH:
                raise BadZipSignatureError(
                    f"Archive does not start with a ZIP Local File Header (found {first_sig!r})."
                )

            offset = 0
            while offset < archive_size:
                f.seek(offset)
                sig = f.read(4)
                if sig in (SIG_CDFH, SIG_EOCD):
                    break
                if sig != SIG_LFH:
                    raise CorruptArchiveError(
                        f"Unexpected signature {sig!r} at offset {offset}; cannot safely determine entry boundaries."
                    )
                if offset + 30 > archive_size:
                    raise CorruptArchiveError(f"Truncated Local File Header at offset {offset}.")

                f.seek(offset)
                lfh_buf = _read_exact(f, 30)
                if len(lfh_buf) < 30:
                    raise CorruptArchiveError(f"Truncated Local File Header at offset {offset}.")

                (
                    _,
                    _ver_needed,
                    flag_bits,
                    method,
                    mod_time,
                    mod_date,
                    crc32,
                    comp_size,
                    uncomp_size,
                    fn_len,
                    extra_len,
                ) = struct.unpack(STRUCT_LFH, lfh_buf)

                if offset + 30 + fn_len + extra_len > archive_size:
                    raise CorruptArchiveError(f"Truncated Local File Header metadata at offset {offset}.")

                fn_bytes = _read_exact(f, fn_len)
                extra_bytes = _read_exact(f, extra_len)
                if len(fn_bytes) < fn_len or len(extra_bytes) < extra_len:
                    raise CorruptArchiveError(f"Truncated Local File Header metadata at offset {offset}.")

                if flag_bits & 0x0800:
                    filename = fn_bytes.decode("utf-8", errors="replace")
                else:
                    try:
                        filename = fn_bytes.decode("utf-8")
                    except UnicodeDecodeError:
                        filename = fn_bytes.decode("cp437", errors="replace")

                _sanitize_path(filename, Path.cwd())

                if flag_bits & 0x01:
                    raise UnsupportedCompressionError(
                        f"Cannot recover encrypted entry '{filename}' without Central Directory."
                    )
                if flag_bits & 0x08:
                    raise CorruptArchiveError(
                        f"Cannot safely recover entry '{filename}': data descriptor flag (bit 3) is set, "
                        "making entry boundaries ambiguous without a Central Directory."
                    )
                if method not in (0, 8):
                    raise UnsupportedCompressionError(
                        f"Unsupported compression method {method} for entry '{filename}' during recovery."
                    )

                if uncomp_size == 0xFFFFFFFF or comp_size == 0xFFFFFFFF:
                    uncomp_size, comp_size = self._parse_zip64_lfh_extra(
                        extra_bytes, uncomp_size, comp_size
                    )
                    if uncomp_size == 0xFFFFFFFF or comp_size == 0xFFFFFFFF:
                        raise CorruptArchiveError(
                            f"Missing ZIP64 size fields in Local File Header for '{filename}'."
                        )

                data_offset = offset + 30 + fn_len + extra_len
                next_offset = data_offset + comp_size
                if next_offset > archive_size:
                    raise CorruptArchiveError(
                        f"Entry '{filename}' payload extends beyond archive end ({next_offset} > {archive_size}); "
                        "archive is truncated mid-entry."
                    )

                # Validate payload decompression and CRC32 in memory before any writes
                f.seek(data_offset)
                decompressor = None if method == 0 else zlib.decompressobj(-15)
                running_crc = 0
                bytes_decompressed = 0
                remaining = comp_size
                while remaining > 0:
                    chunk = _read_exact(f, min(self.chunk_size, remaining))
                    if not chunk:
                        raise CorruptArchiveError(
                            f"Unexpected EOF validating compressed stream for '{filename}'."
                        )
                    remaining -= len(chunk)
                    if decompressor is None:
                        out_chunk = chunk
                    else:
                        try:
                            out_chunk = decompressor.decompress(chunk)
                        except zlib.error as exc:
                            raise CorruptArchiveError(
                                f"Corrupted DEFLATE stream for '{filename}' at offset {offset}: {exc}"
                            ) from exc
                    if out_chunk:
                        running_crc = zlib.crc32(out_chunk, running_crc) & 0xFFFFFFFF
                        bytes_decompressed += len(out_chunk)

                if decompressor is not None:
                    try:
                        trailing = decompressor.flush()
                    except zlib.error as exc:
                        raise CorruptArchiveError(
                            f"Corrupted DEFLATE stream for '{filename}' at offset {offset}: {exc}"
                        ) from exc
                    if trailing:
                        running_crc = zlib.crc32(trailing, running_crc) & 0xFFFFFFFF
                        bytes_decompressed += len(trailing)

                if bytes_decompressed != uncomp_size:
                    raise CorruptArchiveError(
                        f"Size mismatch for '{filename}': expected {uncomp_size}, got {bytes_decompressed}."
                    )
                if (crc32 != 0 or bytes_decompressed > 0) and running_crc != crc32:
                    raise ChecksumError(
                        f"CRC32 mismatch for '{filename}': expected {crc32:#010x}, got {running_crc:#010x}."
                    )

                is_dir = filename.endswith("/")
                entries.append(
                    ZipEntry(
                        filename=filename,
                        compression_method=method,
                        compressed_size=comp_size,
                        uncompressed_size=uncomp_size,
                        crc32=crc32,
                        local_header_offset=offset,
                        is_dir=is_dir,
                        flag_bits=flag_bits,
                        mod_time=mod_time,
                        mod_date=mod_date,
                        external_attr=0,
                    )
                )
                offset = next_offset

        if not entries:
            raise CorruptArchiveError("No valid ZIP entries found during Local File Header recovery.")

        entries.sort(key=lambda e: e.local_header_offset, reverse=True)
        self._entries = entries
        return entries

    def extract_entry(
        self,
        entry: ZipEntry,
        output_dir: str | os.PathLike,
        archive_file: BinaryIO | None = None,
        enable_sparse: bool = False,
        on_bytes_progress: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        *,
        no_replace: bool = False,
        unique_stage: bool = False,
        _resolved_out: Path | None = None,
        _parent_cache: dict[Path, Path] | None = None,
        _created_dirs: set[Path] | None = None,
    ) -> str:
        """Extracts a single entry, validates CRC32, and atomically stages the file."""
        out_root = _resolved_out if _resolved_out is not None else Path(output_dir).resolve()
        if _created_dirs is None or out_root not in _created_dirs:
            out_root.mkdir(parents=True, exist_ok=True)
            if _created_dirs is not None:
                _created_dirs.add(out_root)
        target = _sanitize_path(
            entry.filename,
            out_root,
            resolved_out=out_root,
            parent_cache=_parent_cache,
        )

        if entry.is_dir:
            if _created_dirs is None or target not in _created_dirs:
                target.mkdir(parents=True, exist_ok=True)
                if _created_dirs is not None:
                    _created_dirs.add(target)
            return str(target)

        is_encrypted = bool(entry.flag_bits & 0x01)
        if is_encrypted and self.password is None:
            raise ZipFormatError(f"Entry '{entry.filename}' is encrypted; password required.")

        if entry.compression_method == 99 and is_encrypted:
            return self._extract_aes_entry(
                entry, target, on_bytes_progress=on_bytes_progress,
                cancel_event=cancel_event, no_replace=no_replace, unique_stage=unique_stage,
            )

        if entry.compression_method not in (0, 8):
            raise UnsupportedCompressionError(
                f"Unsupported compression method {entry.compression_method} for entry '{entry.filename}'"
            )

        if _created_dirs is None or target.parent not in _created_dirs:
            target.parent.mkdir(parents=True, exist_ok=True)
            if _created_dirs is not None:
                _created_dirs.add(target.parent)

        close_after = False
        if archive_file is None:
            if self.archive_path is None:
                raise ValueError("archive_path must be specified")
            f = open(self.archive_path, "rb")
            close_after = True
        else:
            f = archive_file

        if unique_stage and not no_replace:
            raise ValueError("Unique ZIP stages require no-replace publication")
        temp_target = target.with_name(
            f".zeroextract-{secrets.token_hex(16)}.unpack_part" if unique_stage
            else target.name + ".unpack_part"
        )
        owns_stage = False
        try:
            f.seek(entry.local_header_offset)
            lfh_buf = _read_exact(f, 30)
            if len(lfh_buf) < 30 or not lfh_buf.startswith(SIG_LFH):
                raise BadZipSignatureError(
                    f"Invalid Local File Header at offset {entry.local_header_offset} for '{entry.filename}'"
                )

            lfh = struct.unpack(STRUCT_LFH, lfh_buf)
            lfh_fn_len = lfh[9]
            lfh_extra_len = lfh[10]
            data_offset = entry.local_header_offset + 30 + lfh_fn_len + lfh_extra_len

            f.seek(data_offset)

            # Decompressor setup
            if entry.compression_method == 0:
                decompressor = None
            else:
                # Raw DEFLATE without zlib wrapper
                decompressor = zlib.decompressobj(-15)

            running_crc = 0
            bytes_written = 0
            remaining_comp = entry.compressed_size

            decrypter: _ZipCryptoDecrypter | None = None
            if is_encrypted:
                assert self.password is not None
                if remaining_comp < 12:
                    raise CorruptArchiveError(
                        f"Encrypted entry '{entry.filename}' is truncated (missing 12-byte header)."
                    )
                decrypter = _ZipCryptoDecrypter(self.password.encode("utf-8"))
                enc_hdr = decrypter.decrypt(_read_exact(f, 12))
                remaining_comp -= 12
                check_byte = (entry.mod_time >> 8) & 0xFF if (entry.flag_bits & 0x08) else (entry.crc32 >> 24) & 0xFF
                if enc_hdr[11] != check_byte:
                    raise ZipFormatError(f"Incorrect password for entry '{entry.filename}'.")

            # Windows long path handling
            target_str = str(temp_target)
            if sys.platform == "win32" and len(target_str) >= 260 and not target_str.startswith("\\\\?\\"):
                target_str = "\\\\?\\" + os.path.abspath(target_str)

            with open(target_str, "xb" if no_replace else "wb") as out_f:
                owns_stage = True
                while remaining_comp > 0:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Extraction cancelled by user.")
                    read_len = min(self.chunk_size, remaining_comp)
                    chunk = _read_exact(f, read_len)
                    if len(chunk) < read_len:
                        raise CorruptArchiveError(
                            f"Unexpected EOF reading compressed stream for '{entry.filename}'"
                        )
                    remaining_comp -= len(chunk)

                    if decrypter is not None:
                        chunk = decrypter.decrypt(chunk)

                    if decompressor is None:
                        out_chunk = chunk
                    else:
                        try:
                            out_chunk = decompressor.decompress(chunk)
                        except zlib.error as exc:
                            raise CorruptArchiveError(
                                f"Corrupted DEFLATE compressed stream for '{entry.filename}': {exc}"
                            ) from exc

                    if out_chunk:
                        out_f.write(out_chunk)
                        running_crc = zlib.crc32(out_chunk, running_crc) & 0xFFFFFFFF
                        bytes_written += len(out_chunk)
                        if on_bytes_progress is not None:
                            on_bytes_progress(len(out_chunk), entry.filename)

                if decompressor is not None:
                    try:
                        trailing = decompressor.flush()
                    except zlib.error as exc:
                        raise CorruptArchiveError(
                            f"Corrupted DEFLATE compressed stream for '{entry.filename}': {exc}"
                        ) from exc
                    if trailing:
                        out_f.write(trailing)
                        running_crc = zlib.crc32(trailing, running_crc) & 0xFFFFFFFF
                        bytes_written += len(trailing)
                        if on_bytes_progress is not None:
                            on_bytes_progress(len(trailing), entry.filename)

                out_f.flush()
                sync_file(out_f.fileno())

            # Verification: CRC32 check
            if entry.crc32 != 0 or bytes_written > 0:
                if running_crc != entry.crc32:
                    if temp_target.exists():
                        temp_target.unlink()
                    raise ChecksumError(
                        f"CRC32 mismatch for '{entry.filename}': expected {entry.crc32:#010x}, got {running_crc:#010x}"
                    )

            # Verification: uncompressed size check
            if bytes_written != entry.uncompressed_size:
                if temp_target.exists():
                    temp_target.unlink()
                raise CorruptArchiveError(
                    f"Size mismatch for '{entry.filename}': expected {entry.uncompressed_size}, got {bytes_written}"
                )

            # Atomic commit
            if no_replace:
                publish_new_file(temp_target, target)
            elif temp_target.exists():
                durable_replace(temp_target, target)

            # Preserve timestamp if available
            ts = _dos_to_timestamp(entry.mod_date, entry.mod_time)
            if ts > 0:
                try:
                    os.utime(target, (ts, ts))
                except Exception as exc:
                    logger.debug("Failed to set utime on '%s': %s", target, exc)

            return str(target)

        except BaseException:
            if (owns_stage or not no_replace) and temp_target.exists():
                try:
                    temp_target.unlink()
                except OSError:
                    pass
            raise
        finally:
            if close_after:
                f.close()

    def _extract_aes_entry(
        self,
        entry: ZipEntry,
        target: Path,
        on_bytes_progress: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        *,
        no_replace: bool = False,
        unique_stage: bool = False,
    ) -> str:
        """Extracts an AES-encrypted ZIP entry via pyzipper if installed."""
        if self.archive_path is None:
            raise ValueError("archive_path must be specified for AES-ZIP extraction")
        try:
            import pyzipper  # type: ignore
        except ImportError as exc:
            raise UnsupportedCompressionError(
                f"Entry '{entry.filename}' uses AES encryption; install 'pyzipper' to extract AES-ZIP."
            ) from exc

        assert self.password is not None
        target.parent.mkdir(parents=True, exist_ok=True)
        if unique_stage and not no_replace:
            raise ValueError("Unique ZIP stages require no-replace publication")
        temp_target = target.with_name(
            f".zeroextract-{secrets.token_hex(16)}.unpack_part" if unique_stage
            else target.name + ".unpack_part"
        )
        owns_stage = False
        try:
            with pyzipper.AESZipFile(self.archive_path, "r") as azf:
                azf.setpassword(self.password.encode("utf-8"))
                access = "xb" if no_replace else "wb"
                with azf.open(entry.filename) as src, temp_target.open(access) as dst:
                    owns_stage = True
                    while chunk := src.read(self.chunk_size):
                        if cancel_event is not None and cancel_event.is_set():
                            raise InterruptedError("Extraction cancelled by user.")
                        dst.write(chunk)
                        if on_bytes_progress is not None:
                            on_bytes_progress(len(chunk), entry.filename)
                    dst.flush()
                    sync_file(dst.fileno())
            if no_replace:
                publish_new_file(temp_target, target)
            else:
                durable_replace(temp_target, target)
        finally:
            if owns_stage and temp_target.exists():
                temp_target.unlink()
        return str(target)

    def extract_all(
        self,
        output_dir: str | os.PathLike,
        on_progress: Optional[Callable[[ZipEntry, int, int, int, int], None]] = None,
        on_member_extracted: Optional[Callable[[str], None]] = None,
        on_bytes_progress: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        completed_members: Optional[set[str] | Mapping[str, Any]] = None,
        on_entry_extracted: Optional[Callable[[ZipEntry], None]] = None,
        journal_path: Optional[str | os.PathLike] = None,
        on_batch_start: Optional[Callable[[list[ZipEntry]], None]] = None,
        on_batch_committed: Optional[Callable[[list[ZipEntry]], None]] = None,
        batch_min_headroom: int = 0,
    ) -> list[str]:
        """Extracts entries strictly tail-to-head and truncates archive in lockstep.

        Args:
            output_dir: Destination root directory.
            journal_path: Optional explicit journal path checked against output
                destination collisions before any archive mutation occurs.
        """
        path = self.archive_path
        if path is None:
            raise ValueError("archive_path must be specified")

        if self._entries:
            entries = self._entries
        else:
            entries = self.scan_central_directory()

        out_root = Path(output_dir).resolve()
        validate_zip_output_collisions(
            entries,
            out_root,
            archive_path=path,
            journal_path=journal_path,
        )
        out_root.mkdir(parents=True, exist_ok=True)
        parent_cache: dict[Path, Path] = {out_root: out_root}
        created_dirs: set[Path] = {out_root}

        extracted_paths: list[str] = []
        cumulative_freed = 0
        total_count = len(entries)

        completed_map: dict[str, dict[str, Any]] = (
            TransactionJournal.resolve_completed_entries(completed_members, entries)
            if completed_members
            else {}
        )
        verified_completed: set[str] = set()

        with open(path, "r+b", buffering=0) as arch_file:
            arch_file.seek(0, io.SEEK_END)
            curr_size = arch_file.tell()

            for entry in entries:
                rec_id = TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset)
                if rec_id not in completed_map:
                    continue
                target = _sanitize_path(
                    entry.filename,
                    out_root,
                    resolved_out=out_root,
                    parent_cache=parent_cache,
                )
                meta = completed_map[rec_id]
                has_meta = (
                    isinstance(meta, dict)
                    and "uncompressed_size" in meta
                    and not (
                        meta.get("uncompressed_size", 0) == 0
                        and meta.get("crc32", 0) == 0
                        and entry.uncompressed_size > 0
                    )
                )
                exp_size = int(meta["uncompressed_size"]) if has_meta else entry.uncompressed_size
                exp_crc = int(meta.get("crc32", entry.crc32)) if has_meta else entry.crc32

                if has_meta and (exp_size != entry.uncompressed_size or (exp_crc & 0xFFFFFFFF) != (entry.crc32 & 0xFFFFFFFF)):
                    raise CorruptArchiveError(
                        f"Journal completion metadata mismatch for '{entry.filename}'."
                    )

                if verify_extracted_output(target, exp_size, exp_crc, is_dir=entry.is_dir):
                    verified_completed.add(rec_id)
                elif entry_has_intact_payload(arch_file, entry, curr_size):
                    # Output missing or stale while archive still holds the member intact: re-extract cleanly.
                    continue
                else:
                    raise CorruptArchiveError(
                        f"Cannot resume '{Path(path).name}': previously completed output '{entry.filename}' "
                        f"is missing or modified at '{target}' and is no longer present in the archive."
                    )

            if (on_batch_start is None) != (on_batch_committed is None):
                raise ValueError("Both ZIP batch journal callbacks are required")
            if on_batch_start is not None and on_batch_committed is not None:
                from zeroextract.fs.headroom import HeadroomMonitor

                monitor = HeadroomMonitor()
                idx = 0
                while idx < total_count:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Extraction cancelled by user.")
                    entry = entries[idx]
                    rec_id = TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset)
                    if rec_id in verified_completed:
                        batch = [entry]
                        extracted_paths.append(str(_sanitize_path(entry.filename, out_root)))
                    else:
                        batch = []
                        budget = 0
                        try:
                            free = monitor.get_free_space(out_root)
                            journal_reserve = 2 * Path(journal_path).stat().st_size if journal_path else 0
                        except OSError:
                            free = 0
                            journal_reserve = 0
                        while idx + len(batch) < total_count and len(batch) < 256:
                            candidate = entries[idx + len(batch)]
                            candidate_id = TransactionJournal.entry_record_id(candidate.filename, candidate.local_header_offset)
                            if candidate_id in verified_completed:
                                break
                            needed = candidate.uncompressed_size + 4096
                            if batch and (budget + needed > 8 * 1024 * 1024 or
                                          free < batch_min_headroom + journal_reserve + budget + needed):
                                break
                            batch.append(candidate)
                            budget += needed
                        on_batch_start(batch)
                        for member in batch:
                            if cancel_event is not None and cancel_event.is_set():
                                raise InterruptedError("Extraction cancelled by user.")
                            dest_path = self.extract_entry(
                                member, out_root, archive_file=arch_file, enable_sparse=False,
                                on_bytes_progress=on_bytes_progress, cancel_event=cancel_event,
                                on_space_saved=on_space_saved, no_replace=True, unique_stage=True,
                                _resolved_out=out_root, _parent_cache=parent_cache, _created_dirs=created_dirs,
                            )
                            extracted_paths.append(dest_path)
                        on_batch_committed(batch)
                        for member in batch:
                            if on_entry_extracted is not None:
                                on_entry_extracted(member)
                            if on_member_extracted is not None:
                                on_member_extracted(member.filename)

                    arch_file.seek(0, io.SEEK_END)
                    curr_size = arch_file.tell()
                    offset = batch[-1].local_header_offset
                    freed = self.truncator.truncate_tail(arch_file, offset) if curr_size > offset else 0
                    cumulative_freed += freed
                    if freed > 0 and on_space_saved is not None:
                        on_space_saved(freed)
                    for member in batch:
                        idx += 1
                        if on_progress is not None:
                            on_progress(member, freed if member is batch[-1] else 0, cumulative_freed, idx, total_count)
                return extracted_paths

            for idx, entry in enumerate(entries):
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Extraction cancelled by user.")
                target = _sanitize_path(
                    entry.filename,
                    out_root,
                    resolved_out=out_root,
                    parent_cache=parent_cache,
                )
                rec_id = TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset)
                if rec_id in verified_completed:
                    extracted_paths.append(str(target))
                else:
                    dest_path = self.extract_entry(
                        entry,
                        out_root,
                        archive_file=arch_file,
                        enable_sparse=False,
                        on_bytes_progress=on_bytes_progress,
                        cancel_event=cancel_event,
                        on_space_saved=on_space_saved,
                        _resolved_out=out_root,
                        _parent_cache=parent_cache,
                        _created_dirs=created_dirs,
                    )
                    extracted_paths.append(dest_path)
                    if on_entry_extracted is not None:
                        on_entry_extracted(entry)
                    if on_member_extracted is not None:
                        on_member_extracted(entry.filename)

                # Physical truncation of archive up to entry's local header offset
                # Since entries are sorted descending, this strictly shrinks the archive tail
                arch_file.seek(0, io.SEEK_END)
                curr_size = arch_file.tell()
                freed = 0
                if curr_size > entry.local_header_offset:
                    freed = self.truncator.truncate_tail(arch_file, entry.local_header_offset)
                    cumulative_freed += freed
                    if freed > 0 and on_space_saved is not None:
                        on_space_saved(freed)

                if on_progress is not None:
                    on_progress(entry, freed, cumulative_freed, idx + 1, total_count)

        return extracted_paths

    def extract(
        self,
        archive_path: str | os.PathLike | None = None,
        output_dir: str | os.PathLike | None = None,
        on_progress: Optional[Callable] = None,
        on_member_extracted: Optional[Callable[[str], None]] = None,
        on_bytes_progress: Optional[Callable[[int, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        completed_members: Optional[set[str] | Mapping[str, Any]] = None,
        on_entry_extracted: Optional[Callable[[ZipEntry], None]] = None,
        journal_path: Optional[str | os.PathLike] = None,
        on_batch_start: Optional[Callable[[list[ZipEntry]], None]] = None,
        on_batch_committed: Optional[Callable[[list[ZipEntry]], None]] = None,
        batch_min_headroom: int = 0,
    ) -> list[str]:
        """Convenience method for extraction with optional archive_path override."""
        if archive_path is not None:
            self.archive_path = os.fspath(archive_path)
        if output_dir is None:
            raise ValueError("output_dir must be specified")
        return self.extract_all(
            output_dir,
            on_progress=on_progress,
            on_member_extracted=on_member_extracted,
            on_bytes_progress=on_bytes_progress,
            cancel_event=cancel_event,
            on_space_saved=on_space_saved,
            completed_members=completed_members,
            on_entry_extracted=on_entry_extracted,
            journal_path=journal_path,
            on_batch_start=on_batch_start,
            on_batch_committed=on_batch_committed,
            batch_min_headroom=batch_min_headroom,
        )
