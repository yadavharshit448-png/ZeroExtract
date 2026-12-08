"""Create a new, verified ZIP from intact members of a paused ZIP extraction."""
from __future__ import annotations

import datetime
import os
from pathlib import Path, PurePosixPath
import struct
import zipfile
import zlib

from zeroextract.formats.zip_reverse import ZipEntry, entry_has_intact_payload
from zeroextract.safety.exceptions import JournalError
from zeroextract.safety.journal import TransactionJournal
from zeroextract.safety.paths import collision_key
from zeroextract.safety.publish import staged_new_file

_CHUNK = 1024 * 1024


def _safe_dos_datetime(mod_date: int, mod_time: int) -> tuple[int, int, int, int, int, int]:
    """Decode MS-DOS date/time integers into a valid ZipInfo 6-tuple."""
    year = min(2107, max(1980, ((mod_date >> 9) & 0x7F) + 1980))
    month = min(12, max(1, (mod_date >> 5) & 0x0F))
    day = min(31, max(1, mod_date & 0x1F))
    hour = min(23, (mod_time >> 11) & 0x1F)
    minute = min(59, (mod_time >> 5) & 0x3F)
    second = min(59, (mod_time & 0x1F) * 2)
    try:
        datetime.datetime(year, month, day, hour, minute, second)
        return (year, month, day, hour, minute, second)
    except ValueError:
        return (1980, 1, 1, 0, 0, 0)


def _sanitized_external_attr(external_attr: int, is_dir: bool) -> int:
    """Mask mode bits to regular file/directory permissions without special or symlink flags."""
    unix_mode = (int(external_attr) >> 16) & 0xFFFF
    perm = unix_mode & 0o777
    if is_dir:
        safe_unix = (0o040000 | (perm or 0o755)) << 16
        return safe_unix | 0x10
    safe_unix = ((0o100000 | (perm or 0o644)) << 16) if unix_mode else 0
    safe_dos = (int(external_attr) & 0x21) or 0x20
    return safe_unix | safe_dos


def restore_remaining_zip(archive: Path, output_dir: Path, destination: Path) -> int:
    """Write intact archive members to a new ZIP; never change the paused extraction.

    Members whose payload has already been reclaimed are omitted only if recorded
    completed. A corrupt or unsupported remaining member aborts the entire operation.
    """
    archive, output_dir, destination = map(Path, (archive, output_dir, destination))
    journal_path, exists = TransactionJournal.resolve_journal_path(archive, output_dir)
    if not exists:
        raise JournalError("A ZIP resume journal is required.")
    if collision_key(destination) in (collision_key(archive), collision_key(journal_path)):
        raise JournalError("Restoration destination collides with the archive or resume journal.")
    data = TransactionJournal.validate_existing_file(journal_path)
    if not data.get("archive_path") or Path(data["archive_path"]).resolve() != archive.resolve():
        raise JournalError("The resume journal does not identify this archive.")
    if not data.get("planned_entries"):
        raise JournalError("The resume journal has no saved ZIP member plan.")
    try:
        entries = [ZipEntry(**item) for item in data["planned_entries"]]
    except (TypeError, KeyError) as exc:
        raise JournalError("The resume journal contains invalid ZIP member metadata.") from exc
    completed = TransactionJournal.resolve_completed_entries(data["completed_members"], entries)
    ids = [TransactionJournal.entry_record_id(e.filename, e.local_header_offset) for e in entries]
    if len(ids) != len(set(ids)) or len({e.filename for e in entries}) != len(entries):
        raise JournalError("Duplicate ZIP members are not supported for restoration.")
    if any(key not in ids for key in data["pending_zip_batch"]):
        raise JournalError("The resume journal contains an unknown pending member.")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    selected = []
    with archive.open("rb") as src:
        size = os.fstat(src.fileno()).st_size
        for entry, key in zip(entries, ids):
            clean_name = entry.filename.replace("\\", "/")
            name_path = PurePosixPath(clean_name)
            if (
                not entry.filename
                or "\x00" in entry.filename
                or name_path.is_absolute()
                or ".." in name_path.parts
                or any(":" in part for part in name_path.parts)
            ):
                raise JournalError("Unsafe ZIP member path in the resume journal.")
            if not all(
                isinstance(v, int) and not isinstance(v, bool) and v >= 0
                for v in (
                    entry.compressed_size,
                    entry.uncompressed_size,
                    entry.local_header_offset,
                    entry.crc32,
                    entry.flag_bits,
                    entry.compression_method,
                    entry.mod_time,
                    entry.mod_date,
                    entry.external_attr,
                )
            ):
                raise JournalError("Invalid ZIP member sizes or flags in the resume journal.")
            if not entry_has_intact_payload(src, entry, size):
                if key not in completed or key in data["pending_zip_batch"]:
                    raise JournalError(f"Archive data is missing for remaining member '{entry.filename}'.")
                continue
            if entry.flag_bits & 1 or entry.flag_bits & 0x40:
                raise JournalError(f"Encrypted member '{entry.filename}' is not supported.")
            if entry.compression_method not in (0, 8):
                raise JournalError(f"Compression method {entry.compression_method} is not supported.")
            src.seek(entry.local_header_offset)
            header = src.read(30)
            if len(header) != 30 or header[:4] != b"PK\x03\x04":
                raise JournalError(f"Invalid ZIP local header for '{entry.filename}'.")
            fields = struct.unpack("<4s5H3I2H", header)
            name = src.read(fields[9])
            if len(name) != fields[9]:
                raise JournalError(f"Truncated ZIP local header name for '{entry.filename}'.")
            try:
                decoded = name.decode("utf-8" if fields[2] & 0x800 else "cp437")
            except UnicodeDecodeError as exc:
                raise JournalError("Invalid ZIP member name.") from exc
            if (
                decoded != entry.filename
                or fields[3] != entry.compression_method
                or fields[2] != entry.flag_bits
            ):
                raise JournalError(f"ZIP local header does not match the journal for '{entry.filename}'.")
            selected.append((entry, clean_name, entry.local_header_offset + 30 + fields[9] + fields[10]))
        with staged_new_file(destination) as staged:
            with zipfile.ZipFile(staged, "w", allowZip64=True) as out:
                for entry, clean_name, offset in selected:
                    arcname = clean_name if (not entry.is_dir or clean_name.endswith("/")) else clean_name + "/"
                    info = zipfile.ZipInfo(
                        arcname,
                        date_time=_safe_dos_datetime(entry.mod_date, entry.mod_time),
                    )
                    info.compress_type = (
                        zipfile.ZIP_DEFLATED if entry.compression_method == 8 else zipfile.ZIP_STORED
                    )
                    info.external_attr = _sanitized_external_attr(entry.external_attr, entry.is_dir)
                    info.file_size = entry.uncompressed_size
                    src.seek(offset)
                    remaining = entry.compressed_size
                    crc = total = 0
                    dec = zlib.decompressobj(-15) if entry.compression_method == 8 else None
                    with out.open(info, "w", force_zip64=entry.uncompressed_size >= zipfile.ZIP64_LIMIT) as member:
                        while remaining:
                            chunk = src.read(min(_CHUNK, remaining))
                            if not chunk:
                                raise JournalError(f"Truncated payload for '{entry.filename}'.")
                            remaining -= len(chunk)
                            while chunk:
                                if dec:
                                    plain = dec.decompress(chunk, _CHUNK)
                                    chunk = dec.unconsumed_tail
                                else:
                                    plain, chunk = chunk, b""
                                total += len(plain)
                                if total > entry.uncompressed_size:
                                    raise JournalError(f"Invalid size for '{entry.filename}'.")
                                crc = zlib.crc32(plain, crc)
                                member.write(plain)
                        if dec and (not dec.eof or dec.unused_data):
                            raise JournalError(f"Invalid compressed stream for '{entry.filename}'.")
                    if total != entry.uncompressed_size or crc & 0xFFFFFFFF != entry.crc32:
                        raise JournalError(f"Size or CRC mismatch for '{entry.filename}'.")
            staged.flush()
            with zipfile.ZipFile(staged.name, "r") as check:
                for info in check.infolist():
                    if info.is_dir():
                        continue
                    with check.open(info) as member:
                        while member.read(_CHUNK):
                            pass
    return len(selected)
