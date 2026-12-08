"""Create a new, verified ZIP from intact members of a paused ZIP extraction."""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import struct
import zipfile
import zlib

from zeroextract.formats.zip_reverse import ZipEntry, entry_has_intact_payload
from zeroextract.safety.exceptions import JournalError
from zeroextract.safety.journal import TransactionJournal
from zeroextract.safety.publish import staged_new_file

_CHUNK = 1024 * 1024


def restore_remaining_zip(archive: Path, output_dir: Path, destination: Path) -> int:
    """Write intact archive members to a new ZIP; never change the paused extraction.

    Members whose payload has already been reclaimed are omitted only if recorded
    completed. A corrupt or unsupported remaining member aborts the entire operation.
    """
    archive, output_dir, destination = map(Path, (archive, output_dir, destination))
    journal_path, exists = TransactionJournal.resolve_journal_path(archive, output_dir)
    if not exists:
        raise JournalError("A ZIP resume journal is required.")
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
            name_path = PurePosixPath(entry.filename.replace("\\", "/"))
            if not entry.filename or name_path.is_absolute() or ".." in name_path.parts or any(":" in part for part in name_path.parts):
                raise JournalError("Unsafe ZIP member path in the resume journal.")
            if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in
                       (entry.compressed_size, entry.uncompressed_size, entry.local_header_offset, entry.crc32, entry.flag_bits, entry.compression_method)):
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
            fields = struct.unpack("<4s5H3I2H", header)
            name = src.read(fields[9])
            try:
                decoded = name.decode("utf-8" if fields[2] & 0x800 else "cp437")
            except UnicodeDecodeError as exc:
                raise JournalError("Invalid ZIP member name.") from exc
            if (decoded != entry.filename or fields[3] != entry.compression_method or
                    fields[2] != entry.flag_bits):
                raise JournalError(f"ZIP local header does not match the journal for '{entry.filename}'.")
            selected.append((entry, entry.local_header_offset + 30 + fields[9] + fields[10]))
        with staged_new_file(destination) as staged:
            with zipfile.ZipFile(staged, "w", allowZip64=True) as out:
                for entry, offset in selected:
                    info = zipfile.ZipInfo(entry.filename)
                    info.compress_type = zipfile.ZIP_DEFLATED if entry.compression_method == 8 else zipfile.ZIP_STORED
                    info.external_attr = entry.external_attr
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
                    if total != entry.uncompressed_size or crc & 0xffffffff != entry.crc32:
                        raise JournalError(f"Size or CRC mismatch for '{entry.filename}'.")
            staged.flush()
            with zipfile.ZipFile(staged.name, "r") as check:
                for info in check.infolist():
                    with check.open(info) as member:
                        while member.read(_CHUNK):
                            pass
    return len(selected)
