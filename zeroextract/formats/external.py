"""Extract a single external-decoder stream while retaining the source archive."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile

from zeroextract.safety.journal import durable_replace


def extract_to_file(command, target: Path, size, cancel):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    stage = target.with_name(target.name + ".unpack_part")
    with stage.open("xb") as out, tempfile.TemporaryFile() as errors:
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors) as proc:
                try:
                    written = 0
                    while data := proc.stdout.read(1024 * 1024):
                        if cancel and cancel.is_set():
                            raise InterruptedError("Extraction cancelled")
                        written += len(data)
                        if written > size:
                            raise ValueError(f"Decoder exceeded declared size of {target}")
                        out.write(data)
                except BaseException:
                    proc.kill()
                    raise
                if proc.wait() or written != size:
                    errors.seek(0)
                    raise ValueError(f"Decoder failed for {target}: {errors.read(2048)!r}")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            stage.unlink()
            raise
    durable_replace(stage, target)

