"""7z listing and full-space external decoding with source retention."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading
from typing import Any, Callable, Dict, Iterable, List, Mapping, NamedTuple, Optional

from zeroextract.formats.external import (
    SolidDecoder,
    check_verified_completed,
    compute_file_crc32,
    extract_to_file,
    find_decoder_on_path,
    invoke_extract_to_file,
    parse_decoder_crc32,
    validate_external_targets,
)
from zeroextract.formats.rar_store import target_for
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError

SEVENZ_SIGNATURE = b"7z\xbc\xaf\x27\x1c"
SEVENZ_HEADER_SIZE = 32


class SevenZFileEntry(NamedTuple):
    """Metadata for an entry within a 7z archive."""

    name: str
    size: int
    packed_size: int
    offset: int
    is_dir: bool
    encrypted: bool = False
    block_index: int = -1
    crc32: int | None = None


def is_7z_file(path: str | os.PathLike) -> bool:
    """Checks whether the file starts with the 6-byte 7z magic signature."""
    try:
        with open(path, "rb") as f:
            return f.read(6) == SEVENZ_SIGNATURE
    except OSError:
        return False


def _sanitize_7z_member_name(raw_name: str) -> Optional[str]:
    """Normalizes a 7z member path and rejects path traversal attempts."""
    clean = raw_name.replace("/", os.sep).replace("\\", os.sep)
    if clean.startswith(os.sep) or (len(clean) > 1 and clean[1] == ":"):
        clean = clean.lstrip(os.sep).split(":", 1)[-1].lstrip(os.sep)
    if not clean or ".." in Path(clean).parts:
        return None
    return clean


def _parse_int(value: str, default: int = 0) -> int:
    """Parses an integer field from 7z -slt output, returning default on empty/invalid."""
    value = value.strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def parse_7z_slt_output(output: str) -> List[SevenZFileEntry]:
    """Parses `7z l -slt` technical listing stdout into SevenZFileEntry objects."""
    entries: List[SevenZFileEntry] = []
    output = output.replace("\r\n", "\n")
    # Technical listing separates archive header and each member by blank lines after '----------'
    marker_idx = output.find("----------")
    body = output[marker_idx + len("----------"):] if marker_idx != -1 else output

    for stanza in body.split("\n\n"):
        fields: Dict[str, str] = {}
        for line in stanza.splitlines():
            if " = " in line:
                k, v = line.split(" = ", 1)
                fields[k.strip()] = v if k == "Path" else v.strip()

        raw_path = fields.get("Path")
        if not raw_path:
            continue
        clean_name = _sanitize_7z_member_name(raw_path)
        if clean_name is None:
            continue

        folder_attr = fields.get("Folder", "")
        attrs = fields.get("Attributes", "")
        is_dir = folder_attr == "+" or attrs.startswith("D")

        size = _parse_int(fields.get("Size", ""), -1)
        packed_size = _parse_int(fields.get("Packed Size", "0"))
        offset = _parse_int(fields.get("Offset", "0"))
        block_index = _parse_int(fields.get("Block", "-1"), default=-1)
        encrypted = fields.get("Encrypted", "-") == "+"
        crc32 = 0 if size == 0 else parse_decoder_crc32(fields.get("CRC", ""))

        entries.append(
            SevenZFileEntry(
                name=clean_name,
                size=size,
                packed_size=packed_size,
                offset=offset,
                is_dir=is_dir,
                encrypted=encrypted,
                block_index=block_index,
                crc32=crc32,
            )
        )

    return entries


class SevenZSparseExtractor:
    """Extracts 7z archives in-place with real-time sparse hole-punching."""

    def __init__(self, archive_path: str | os.PathLike, sevenz_bin: Optional[str] = None) -> None:
        self.archive_path = Path(archive_path).resolve()
        if not self.archive_path.exists():
            raise FileNotFoundError(f"Archive not found: {self.archive_path}")

        self.sevenz_bin = sevenz_bin or self._find_7z()
        self.puncher = SparsePuncher()

    def _find_7z(self) -> str:
        """Finds 7z.exe, 7z, 7zz, or 7za executable."""
        standard_paths = [
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
        ]
        for p in standard_paths:
            if os.path.isfile(p):
                return p

        which = find_decoder_on_path("7z", "7zz", "7za")
        if which:
            return which

        raise RuntimeError(
            "No 7-Zip extraction tool found. Please ensure 7-Zip (7z/7zz/7za) is installed."
        )

    def _read_pack_end_offset(self) -> int:
        """Reads the 32-byte 7z signature header to determine where packed streams end."""
        with open(self.archive_path, "rb") as f:
            hdr = f.read(SEVENZ_HEADER_SIZE)
            if len(hdr) < SEVENZ_HEADER_SIZE or hdr[:6] != SEVENZ_SIGNATURE:
                raise CorruptionError("Invalid 7z archive signature header.")
            next_header_offset = struct.unpack_from("<Q", hdr, 12)[0]
            return SEVENZ_HEADER_SIZE + next_header_offset

    def get_entries(self, password: Optional[str] = None) -> List[SevenZFileEntry]:
        """Lists all entries in the 7z archive via `7z l -slt`."""
        pwd_arg = f"-p{password}" if password is not None else "-p"
        cmd = [self.sevenz_bin, "l", "-slt", "-sccUTF-8", pwd_arg, "--", str(self.archive_path)]
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            if "Wrong password" in err or "encrypted" in err.lower():
                raise PermissionError(f"Incorrect or missing password for 7z archive: {err}")
            raise CorruptionError(f"7z listing failed: {err}")
        return parse_7z_slt_output(res.stdout)

    def extract(
        self,
        output_dir: str | os.PathLike,
        progress_cb: Optional[Callable[[str, int, int, int], None]] = None,
        enable_sparse_punch: bool = True,
        password: Optional[str] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_member_extracted: Optional[Callable[[str], None]] = None,
        completed_members: Optional[Mapping[str, Any] | set[str]] = None,
        on_member_committed: Optional[Callable[[str, int, int], None]] = None,
        reclaim_staging: Optional[Iterable[str | os.PathLike]] = None,
        on_member_staging: Optional[Callable[[Path], None]] = None,
    ) -> int:
        """Extracts all files via external 7z decoder with source retention and verified resume.

        Args:
            output_dir: Destination directory.
            progress_cb: Callback (filename, bytes_extracted, total_unpacked, total_packed).
            enable_sparse_punch: Unused (retained for API compatibility; source is retained).
            password: Optional archive password.
            on_space_saved: Unused (retained for API compatibility).
            cancel_event: Optional threading.Event to safely abort extraction.
            on_member_extracted: Callback invoked with each completed member name.
            completed_members: Optional previously committed member map or name set for resume.
            on_member_committed: Callback invoked with (name, size, crc32) after durable commit.

        Returns:
            Number of files extracted (including verified skipped files on resume).
        """
        out_dir = Path(output_dir).resolve()

        entries = self.get_entries(password=password)
        file_entries = [e for e in entries if not e.is_dir]
        total_unpacked = sum(e.size for e in file_entries)
        total_packed = sum(e.packed_size for e in file_entries)

        if not entries or any(e.size < 0 for e in file_entries):
            raise ValueError("Cannot establish unpacked size for external 7z decoder")

        validate_external_targets(entries, out_dir, target_for)

        verified_skip: set[str] = set()
        remaining_unpacked = 0
        for entry in entries:
            dest = target_for(out_dir, entry.name)
            if check_verified_completed(
                entry.name,
                dest,
                entry.size,
                completed_members,
                is_dir=entry.is_dir,
            ):
                verified_skip.add(entry.name)
            elif not entry.is_dir:
                if dest.exists():
                    raise FileExistsError(dest)
                remaining_unpacked += entry.size

        out_dir.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(out_dir).free < remaining_unpacked:
            raise OSError(28, f"External 7z decoding needs {remaining_unpacked} output bytes")

        pwd_arg = f"-p{password}" if password is not None else "-p"
        blocks = [entry.block_index for entry in file_entries if entry.block_index >= 0 and entry.size > 0]
        command = None
        if (not completed_members and not reclaim_staging and len(blocks) > len(set(blocks))
                and all(entry.crc32 is not None for entry in file_entries)):
            command = [self.sevenz_bin, "x", "-so", "-bso0", "-bsp0", pwd_arg, "--", str(self.archive_path)]
        done = 0
        with SolidDecoder(command, len(file_entries), cancel_event) as batch:
            for entry in entries:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Extraction cancelled by user.")
                dest = target_for(out_dir, entry.name)
                if entry.is_dir:
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                done += entry.size
                if entry.name in verified_skip:
                    if progress_cb:
                        progress_cb(entry.name, done, total_unpacked, total_packed)
                    continue
                crc_val = batch.try_extract(
                    dest, entry.size, entry.crc32,
                    reclaim_staging_paths=reclaim_staging, on_staging=on_member_staging,
                )
                if crc_val is None:
                    cmd = [self.sevenz_bin, "x", "-so", "-spd", pwd_arg, "--",
                           str(self.archive_path), entry.name]
                    crc_val = invoke_extract_to_file(
                        extract_to_file, cmd, dest, entry.size, cancel_event,
                        reclaim_staging_paths=reclaim_staging, on_staging=on_member_staging,
                    )
                if crc_val is None and dest.exists():
                    crc_val = compute_file_crc32(dest)
                if on_member_committed:
                    on_member_committed(entry.name, entry.size, int(crc_val or 0))
                if progress_cb:
                    progress_cb(entry.name, done, total_unpacked, total_packed)
                if on_member_extracted:
                    on_member_extracted(entry.name)
        return len(file_entries)


__all__ = [
    "SEVENZ_SIGNATURE",
    "SevenZFileEntry",
    "SevenZSparseExtractor",
    "is_7z_file",
    "parse_7z_slt_output",
]
