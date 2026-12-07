"""Publish archive output without replacing an existing file."""

from contextlib import contextmanager
import os
from pathlib import Path

from zeroextract.safety.journal import sync_file, sync_parent


def publish_new_file(stage: Path, target: Path) -> None:
    """Promote a complete staged file, failing if the destination already exists."""
    if os.name == "nt":
        stage.rename(target)
    else:
        # Atomic exclusive publication in the same directory.
        os.link(stage, target)
        stage.unlink()
        sync_parent(target)


@contextmanager
def staged_new_file(target: Path):
    """Write and validate a new file before publishing it."""
    stage = target.with_name(target.name + ".unpack_part")
    handle = stage.open("xb")
    try:
        with handle:
            yield handle
            handle.flush()
            sync_file(handle.fileno())
        publish_new_file(stage, target)
    finally:
        if stage.exists():
            stage.unlink()
