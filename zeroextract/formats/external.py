"""Extract a single external-decoder stream while retaining the source archive."""

from __future__ import annotations

import inspect
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any, Callable, Iterable, Mapping
import zlib

from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import durable_replace


def _norm_key(path: Path) -> str:
    text = str(path.resolve() if path.exists() else path.absolute())
    return os.path.normcase(text) if os.name == "nt" else text


def compute_file_crc32(path: Path) -> int:
    """Computes streaming CRC32 of an existing regular file."""
    crc = 0
    with path.open("rb") as fh:
        while blk := fh.read(1024 * 1024):
            crc = zlib.crc32(blk, crc)
    return crc & 0xFFFFFFFF


def validate_external_targets(
    entries: Iterable[Any],
    out_dir: Path,
    target_fn: Callable[[Path, str], Path],
) -> None:
    """Rejects duplicate or colliding destination paths before external extraction writes."""
    seen: set[str] = set()
    file_dests: set[Path] = set()
    resolved: list[tuple[Any, Path]] = []
    for entry in entries:
        dest = target_fn(out_dir, entry.name)
        dkey = _norm_key(dest)
        if dkey in seen:
            raise FileExistsError(f"Output collision: {dest}")
        seen.add(dkey)
        resolved.append((entry, dest))
        if not entry.is_dir:
            file_dests.add(dest)
            stage = dest.with_name(dest.name + ".unpack_part")
            skey = _norm_key(stage)
            if skey in seen:
                raise FileExistsError(f"Output collision: {stage}")
            seen.add(skey)
    for entry, dest in resolved:
        if any(parent in file_dests for parent in dest.parents):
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


def extract_to_file(
    command,
    target: Path,
    size,
    cancel,
    *,
    reclaim_staging_paths: Iterable[str | os.PathLike] | None = None,
    on_staging: Optional[Callable[[Path], None]] = None,
) -> int:
    """Streams an external decoder into an atomic staging file and commits ``target``.

    If ``target.name + '.unpack_part'`` already exists on disk, it is unlinked and
    replaced only when its normalized path is present in ``reclaim_staging_paths``
    (session-owned staging recovered from a valid journal). Unowned staging files
    are never overwritten and raise an actionable ``FileExistsError``.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    stage = target.with_name(target.name + ".unpack_part")
    if stage.exists():
        owned_keys = {_norm_key(Path(p)) for p in (reclaim_staging_paths or ())}
        if _norm_key(stage) not in owned_keys:
            raise FileExistsError(
                f"Existing unowned staging file blocks extraction at '{stage}'. "
                f"Remove or move '{stage}' before retrying."
            )
        if stage.is_symlink() or not stage.is_file():
            raise CorruptionError(f"Unsafe staging path on resume: {stage}")
        stage.unlink()
    if on_staging is not None:
        on_staging(stage)
    running_crc = 0
    with stage.open("xb") as out, tempfile.TemporaryFile() as errors:
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors) as proc:
                try:
                    written = 0
                    while data := proc.stdout.read1(1024 * 1024):
                        if cancel and cancel.is_set():
                            raise InterruptedError("Extraction cancelled")
                        written += len(data)
                        if written > size:
                            raise ValueError(f"Decoder exceeded declared size of {target}")
                        out.write(data)
                        running_crc = zlib.crc32(data, running_crc)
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
            if stage.exists():
                stage.unlink()
            raise
    durable_replace(stage, target)
    return running_crc & 0xFFFFFFFF


def invoke_extract_to_file(
    extract_fn: Callable[..., int],
    command: list[str],
    target: Path,
    size: int,
    cancel: Any,
    *,
    reclaim_staging_paths: Iterable[str | os.PathLike] | None = None,
    on_staging: Optional[Callable[[Path], None]] = None,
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

