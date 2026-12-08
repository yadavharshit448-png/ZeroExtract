"""Read-only verification of files published by an interrupted ZIP batch."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

from zeroextract.formats.zip_reverse import (
    ZipEntry,
    _sanitize_path,
    entry_has_intact_payload,
    verify_extracted_output,
)
from zeroextract.safety.exceptions import JournalError
from zeroextract.safety.journal import TransactionJournal


def verify_pending_zip_entries(
    archive: Path,
    output: Path,
    entries: Sequence[ZipEntry],
    pending: Sequence[str],
) -> list[ZipEntry]:
    if not pending:
        return []
    by_id = {
        TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset): entry
        for entry in entries
    }
    if len(pending) != len(set(pending)) or any(key not in by_id for key in pending):
        raise JournalError("ZIP resume journal has invalid pending batch entries.")

    verified = []
    with archive.open("rb") as source:
        archive_size = os.fstat(source.fileno()).st_size
        for key in pending:
            entry = by_id[key]
            if not entry_has_intact_payload(source, entry, archive_size):
                raise JournalError(f"Archive data is missing for interrupted member '{entry.filename}'.")
            target = _sanitize_path(entry.filename, output)
            if not os.path.lexists(target):
                continue
            if not verify_extracted_output(target, entry.uncompressed_size, entry.crc32, is_dir=entry.is_dir):
                raise JournalError(f"Cannot resume because interrupted output '{target}' is not intact.")
            verified.append(entry)
    return verified
