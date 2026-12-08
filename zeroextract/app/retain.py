"""Archive-preserving extraction paths used by the CLI and desktop."""

from __future__ import annotations

import os
from pathlib import Path
from threading import Event
from typing import Callable

from zeroextract.formats.zip_reverse import (
    ZipReverseExtractor,
    _sanitize_path,
    validate_zip_output_collisions,
)
from zeroextract.fs.headroom import HeadroomMonitor


def extract_retained_zip(
    archive: Path,
    output: Path,
    *,
    chunk_size: int,
    cushion: int,
    password: str | None,
    recover: bool,
    cancel_event: Event | None,
    progress: Callable[[str, int], None],
) -> int:
    engine = ZipReverseExtractor(archive, chunk_size=chunk_size, password=password)
    entries = engine.scan_local_headers_for_recovery() if recover else engine.scan_central_directory()
    validate_zip_output_collisions(entries, output, archive_path=archive)
    count = 0
    total = 0
    monitor = HeadroomMonitor()

    def report_progress(size: int, name: str) -> None:
        nonlocal total
        total += size
        progress(name, total)

    resolved_out = output.resolve()
    parent_cache: dict[Path, Path] = {output: resolved_out, resolved_out: resolved_out}
    created_dirs: set[Path] = set()

    with archive.open("rb") as source:
        for entry in entries:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Extraction stopped")
            target = _sanitize_path(
                entry.filename,
                output,
                resolved_out=resolved_out,
                parent_cache=parent_cache,
            )
            if not entry.is_dir:
                stage = target.with_name(target.name + ".unpack_part")
                for path in (target, stage):
                    if os.path.lexists(path):
                        raise FileExistsError(f"Output already exists: {path}")
            parent = target.parent
            while not parent.exists() and parent != parent.parent:
                parent = parent.parent
            monitor.ensure_headroom(parent, (0 if entry.is_dir else entry.uncompressed_size) + 4096, cushion)
            engine.extract_entry(
                entry, output, source, enable_sparse=False,
                on_bytes_progress=report_progress, cancel_event=cancel_event, no_replace=True,
                _resolved_out=resolved_out, _parent_cache=parent_cache, _created_dirs=created_dirs,
            )
            count += not entry.is_dir
    return count
