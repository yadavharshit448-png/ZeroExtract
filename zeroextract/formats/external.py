"""Extract external-decoder streams while retaining the source archive."""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import inspect
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Any, Callable, Iterable, Mapping
import zlib

from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import durable_replace
from zeroextract.safety.paths import collision_key


def find_decoder_on_path(*names: str) -> str | None:
    """Search PATH, then standard Homebrew locations for Finder launches."""
    for name in names:
        executable = shutil.which(name)
        if executable:
            return executable
    if sys.platform == "darwin":
        for directory in ("/opt/homebrew/bin", "/usr/local/bin"):
            for name in names:
                executable = shutil.which(name, path=directory)
                if executable:
                    return executable
    return None


def compute_file_crc32(path: Path) -> int:
    """Computes streaming CRC32 of an existing regular file."""
    crc = 0
    with path.open("rb") as fh:
        while blk := fh.read(1024 * 1024):
            crc = zlib.crc32(blk, crc)
    return crc & 0xFFFFFFFF


def parse_decoder_crc32(value: str) -> int | None:
    if len(value) == 8 and all(char in "0123456789abcdefABCDEF" for char in value):
        return int(value, 16)
    return None


def validate_external_targets(
    entries: Iterable[Any],
    out_dir: Path,
    target_fn: Callable[[Path, str], Path],
) -> None:
    """Rejects duplicate or colliding destination paths before external extraction writes."""
    seen: set[str] = set()
    file_dests: set[str] = set()
    resolved: list[tuple[Any, Path]] = []
    for entry in entries:
        dest = target_fn(out_dir, entry.name)
        dkey = collision_key(dest)
        if dkey in seen:
            raise FileExistsError(f"Output collision: {dest}")
        seen.add(dkey)
        resolved.append((entry, dest))
        if not entry.is_dir:
            file_dests.add(dkey)
            stage = dest.with_name(dest.name + ".unpack_part")
            skey = collision_key(stage)
            if skey in seen:
                raise FileExistsError(f"Output collision: {stage}")
            seen.add(skey)
    for entry, dest in resolved:
        if any(collision_key(parent) in file_dests for parent in dest.parents):
            raise FileExistsError(f"Output path collides with parent file: {entry.name}")


def check_verified_completed(
    entry_name: str,
    target: Path,
    expected_size: int,
    completed_members: Mapping[str, Any] | set[str] | None,
    *,
    is_dir: bool = False,
) -> bool:
    """Returns True if an entry was already durably committed and verified on disk.

    Raises:
        CorruptionError: If a recorded output exists on disk but fails size/CRC verification.
        FileExistsError: If an unverified existing target blocks clean resumption.
    """
    if not completed_members:
        return False

    norm_name = entry_name.replace("\\", "/")
    meta: Any = None
    in_completed = False
    if isinstance(completed_members, Mapping):
        if entry_name in completed_members:
            meta = completed_members[entry_name]
            in_completed = True
        elif norm_name in completed_members:
            meta = completed_members[norm_name]
            in_completed = True
        else:
            for k, v in completed_members.items():
                if k.replace("\\", "/") == norm_name:
                    meta = v
                    in_completed = True
                    break
    else:
        in_completed = entry_name in completed_members or norm_name in completed_members or any(
            x.replace("\\", "/") == norm_name for x in completed_members
        )

    if not in_completed:
        return False

    if is_dir:
        return target.exists() and not target.is_symlink() and target.is_dir()

    if not target.exists():
        # Source is retained for external decoders; missing output can be re-extracted cleanly.
        return False

    if target.is_symlink() or not target.is_file():
        raise CorruptionError(f"Completed output is not a regular file on resume: {target}")

    has_verifiable_crc = (
        isinstance(meta, Mapping)
        and "crc32" in meta
        and "uncompressed_size" in meta
        and not (
            int(meta.get("uncompressed_size", 0)) == 0
            and int(meta.get("crc32", 0)) == 0
            and expected_size > 0
        )
    )
    if not has_verifiable_crc:
        raise FileExistsError(
            f"Cannot verify existing output '{target}' without recorded checksum; clean destination required."
        )

    exp_sz = int(meta["uncompressed_size"])
    exp_crc = int(meta["crc32"]) & 0xFFFFFFFF
    if exp_sz != expected_size:
        raise CorruptionError(
            f"Journal size mismatch for '{entry_name}': expected {expected_size}, recorded {exp_sz}"
        )

    if target.stat().st_nlink != 1 or target.stat().st_size != expected_size:
        raise CorruptionError(
            f"Completed output '{target}' size changed on resume (expected {expected_size} bytes)."
        )

    actual_crc = compute_file_crc32(target)
    if actual_crc != exp_crc:
        raise CorruptionError(
            f"Completed output '{target}' failed CRC32 verification on resume "
            f"(expected {exp_crc:08x}, got {actual_crc:08x})."
        )

    return True


@contextmanager
def _staged_output(
    target: Path,
    *,
    reclaim_staging_paths: Iterable[str | os.PathLike] | None = None,
    on_staging: Callable[[Path], None] | None = None,
):
    """Commit only after the caller has verified the staged payload."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    stage = target.with_name(target.name + ".unpack_part")
    if stage.exists():
        owned_keys = {collision_key(Path(p)) for p in (reclaim_staging_paths or ())}
        if collision_key(stage) not in owned_keys:
            raise FileExistsError(
                f"Existing unowned staging file blocks extraction at '{stage}'. "
                f"Remove or move '{stage}' before retrying."
            )
        if stage.is_symlink() or not stage.is_file():
            raise CorruptionError(f"Unsafe staging path on resume: {stage}")
        stage.unlink()
    if on_staging is not None:
        on_staging(stage)
    with stage.open("xb") as out:
        try:
            yield out
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            if stage.exists():
                stage.unlink()
            raise
    durable_replace(stage, target)


@contextmanager
def _decoder_process(command, cancel=None):
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors) as proc:
            settled = threading.Event()

            def stop_on_cancel() -> None:
                while not settled.wait(0.1):
                    if cancel.is_set():
                        proc.kill()
                        return

            watcher = None
            if cancel is not None:
                watcher = threading.Thread(target=stop_on_cancel, daemon=True)
                watcher.start()
            try:
                yield proc, errors
            finally:
                settled.set()
                if watcher is not None:
                    watcher.join()
                if proc.poll() is None:
                    proc.kill()


def extract_to_file(
    command,
    target: Path,
    size,
    cancel,
    *,
    reclaim_staging_paths: Iterable[str | os.PathLike] | None = None,
    on_staging: Callable[[Path], None] | None = None,
) -> int:
    """Decode and commit a single member without overwriting unowned staging."""
    running_crc = 0
    with _staged_output(target, reclaim_staging_paths=reclaim_staging_paths, on_staging=on_staging) as out:
        with _decoder_process(command, cancel) as (proc, errors):
            written = 0
            while data := proc.stdout.read1(1024 * 1024):
                if cancel and cancel.is_set():
                    raise InterruptedError("Extraction cancelled")
                written += len(data)
                if written > size:
                    raise ValueError(f"Decoder exceeded declared size of {target}")
                out.write(data)
                running_crc = zlib.crc32(data, running_crc)
            returncode = proc.wait()
            if cancel and cancel.is_set():
                raise InterruptedError("Extraction cancelled")
            if returncode or written != size:
                errors.seek(0)
                raise ValueError(f"Decoder failed for {target}: {errors.read(2048)!r}")
    return running_crc & 0xFFFFFFFF


class _BatchMismatch(Exception):
    """The decoder's concatenated output did not match the listing."""


class SolidDecoder:
    """Decode a fresh solid archive in one pass, verifying each output before commit."""

    def __init__(self, command: list[str] | None, file_count: int, cancel) -> None:
        self.command = command
        self.remaining = file_count
        self.cancel = cancel
        self._stack = ExitStack()
        self._proc = None

    def __enter__(self):
        if self.command is not None:
            self._proc, self._errors = self._stack.enter_context(_decoder_process(self.command, self.cancel))
        return self

    def __exit__(self, *exc_info):
        return self._stack.__exit__(*exc_info)

    def _check_cancelled(self) -> None:
        if self.cancel is not None and self.cancel.is_set():
            raise InterruptedError("Extraction cancelled")

    def _check_decoder_exit(self, target: Path) -> None:
        returncode = self._proc.wait()
        self._check_cancelled()
        if returncode:
            self._errors.seek(0)
            raise ValueError(f"Decoder failed for {target}: {self._errors.read(2048)!r}")

    def try_extract(
        self, target: Path, size: int, expected_crc: int | None, *,
        reclaim_staging_paths=None, on_staging=None,
    ) -> int | None:
        """Return the committed CRC, or let the caller use individual extraction."""
        proc = self._proc
        if proc is None:
            return None
        try:
            with _staged_output(target, reclaim_staging_paths=reclaim_staging_paths, on_staging=on_staging) as out:
                crc = 0
                remaining = size
                while remaining:
                    self._check_cancelled()
                    data = proc.stdout.read1(min(remaining, 1024 * 1024))
                    if not data:
                        self._check_decoder_exit(target)
                        raise _BatchMismatch
                    remaining -= len(data)
                    out.write(data)
                    crc = zlib.crc32(data, crc)
                self._check_cancelled()
                if crc != expected_crc:
                    raise _BatchMismatch
                if self.remaining == 1:
                    if proc.stdout.read1(1):
                        raise _BatchMismatch
                    self._check_decoder_exit(target)
        except _BatchMismatch:
            # Keep earlier verified commits. Retry this and later members individually.
            self._stack.close()
            self._proc = None
            return None
        self.remaining -= 1
        return crc


def invoke_extract_to_file(
    extract_fn: Callable[..., int],
    command: list[str],
    target: Path,
    size: int,
    cancel: Any,
    *,
    reclaim_staging_paths: Iterable[str | os.PathLike] | None = None,
    on_staging: Callable[[Path], None] | None = None,
) -> int:
    """Invokes ``extract_fn`` while remaining compatible with 4-arg test doubles."""
    sig_target = getattr(extract_fn, "side_effect", None)
    check_fn = sig_target if callable(sig_target) else extract_fn
    try:
        params = inspect.signature(check_fn).parameters
        accepts_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        params = {}
        accepts_kw = False
    kwargs: dict[str, Any] = {}
    if accepts_kw or "reclaim_staging_paths" in params:
        kwargs["reclaim_staging_paths"] = reclaim_staging_paths
    if accepts_kw or "on_staging" in params:
        kwargs["on_staging"] = on_staging
    return extract_fn(command, target, size, cancel, **kwargs)

