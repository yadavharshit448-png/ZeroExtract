"""Shared verification, locking, staging, and crash-safe reclamation runner."""

from __future__ import annotations

from contextlib import contextmanager
import errno
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import stat
import sys

from zeroextract.formats.rar_store import inspect_fs_capabilities, load_manifest, manifest_key, target_for
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import sync_file, sync_parent
from zeroextract.safety.paths import collision_key

ALIGN = 65536
CUSHION = 1024 * 1024


def identity(path: Path) -> list[int]:
    """Return [st_dev, st_ino, st_size] for handle-identity verification."""
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_size]


def verify_handle(path: Path, handle, expected=None) -> list[int]:
    """Ensure an open file handle still matches the regular file at ``path``."""
    st = os.fstat(handle.fileno())
    current = path.stat()
    ident = [st.st_dev, st.st_ino, st.st_size]
    if (
        not stat.S_ISREG(st.st_mode)
        or st.st_nlink != 1
        or path.is_symlink()
        or ident != [current.st_dev, current.st_ino, current.st_size]
        or (expected is not None and ident != expected)
    ):
        raise CorruptionError(f"File identity changed: {path}")
    return ident


def hash_range(f, offset: int, size: int, cancel=None) -> str:
    """Return SHA-256 hex digest of ``size`` bytes starting at ``offset``."""
    f.seek(offset)
    digest = hashlib.sha256()
    while size:
        if cancel is not None and cancel.is_set():
            raise InterruptedError("Extraction cancelled")
        data = f.read(min(size, 1024 * 1024))
        if not data:
            raise CorruptionError("Short archive stream")
        digest.update(data)
        size -= len(data)
    return digest.hexdigest()


def verify_output(path: Path, size: int, digest: str) -> None:
    """Verify an extracted regular file matches expected size and SHA-256."""
    with path.open("rb") as handle:
        ident = verify_handle(path, handle)
        if ident[2] != size or hash_range(handle, 0, size) != digest:
            raise CorruptionError(f"Output changed: {path}")
        verify_handle(path, handle, ident)


@contextmanager
def durable_stage(target: Path):
    """Exclusive publication, including write-through rename on Windows."""
    stage = target.with_name(".zeroextract-" + secrets.token_hex(16) + ".unpack_part")
    with stage.open("xb") as out:
        try:
            yield out
            out.flush()
            sync_file(out.fileno())
        except BaseException:
            out.close()
            if stage.exists():
                stage.unlink()
            raise
    if os.name == "nt":
        import ctypes

        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        move.restype = ctypes.c_int
        if not move(str(stage), str(target), 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.link(stage, target)
        stage.unlink()
        sync_parent(target)


def check_file(path: Path) -> None:
    """Require a non-symlink regular file with link count 1."""
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise CorruptionError(f"Unsafe file or link: {path}")


def check_cancel(event) -> None:
    """Abort if cancellation was requested."""
    if event is not None and event.is_set():
        raise InterruptedError("Extraction cancelled")


def reclaim_sidecar_path(archive_path: str | os.PathLike, suffix: str) -> Path:
    """Return the normalized sidecar path beside ``archive_path``."""
    archive = Path(archive_path).absolute().resolve()
    return archive.with_name("." + archive.name + suffix)


@contextmanager
def operation_lock(archive: Path, lock_suffix: str, active_message: str):
    """Serialize reclaimers even before a recovery manifest exists."""
    lock = archive.with_name("." + archive.name + lock_suffix)
    if lock.is_symlink():
        raise CorruptionError("Unsafe reclaim lock")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(lock, flags, 0o600)
    try:
        st = os.fstat(fd)
        path_st = lock.stat()
        if st.st_nlink != 1 or (st.st_dev, st.st_ino) != (path_st.st_dev, path_st.st_ino):
            raise CorruptionError("Unsafe reclaim lock identity")
        if os.name == "nt":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise CorruptionError(active_message) from exc
        else:
            import fcntl

            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise CorruptionError(active_message) from exc
        yield
    finally:
        os.close(fd)


def compute_budget(archive: Path, root: Path, records, aligned, puncher, existing, headroom: int) -> dict:
    """Simulate ordered allocations and only currently allocated reclaim ranges."""
    used = peak = reclaimed = 0
    for i, (record, (start, end)) in enumerate(zip(records, aligned)):
        if i not in existing:
            used += ((record["size"] + ALIGN - 1) // ALIGN) * ALIGN
            peak = max(peak, used)
        if end > start:
            ranges = puncher.get_allocated_ranges(archive, start, end - start)
            freed = min(
                end - start,
                sum(max(0, min(end, off + length) - max(start, off)) for off, length in ranges),
            )
            reclaimed += freed
            used -= freed
    available = shutil.disk_usage(root).free
    needed = peak + headroom
    return {
        "required_bytes": needed,
        "available_bytes": available,
        "estimated_reclaim_bytes": reclaimed,
        "fits": available >= needed,
        "members": len(records),
        "total_output_bytes": sum(record["size"] for record in records),
    }


def run_reclaim(
    archive_path,
    output_dir,
    *,
    journal_suffix: str,
    lock_suffix: str,
    unsupported_exc: type[Exception],
    platform_err: str,
    dir_err: str,
    prepare_fn,
    verify_all_fn,
    decode_member_fn,
    member_extent_fn,
    stage_manifest_fn,
    keep_source_ro_during_decode: bool,
    insufficient_space_msg_fn,
    next_space_msg: str,
    block_label: str,
    cancel_event=None,
    progress_cb=None,
    saved_cb=None,
    puncher=None,
    min_headroom: int = CUSHION,
    inspect_only: bool = False,
):
    """Shared verified pre-check, durable staging, checkpointing, and sparse hole-punching loop."""
    if not isinstance(min_headroom, int) or isinstance(min_headroom, bool) or min_headroom < 0:
        raise ValueError("min_headroom must be a nonnegative integer")
    if not (sys.platform == "win32" or sys.platform.startswith("linux")):
        raise unsupported_exc(platform_err)
    archive = Path(archive_path).absolute()
    root = Path(output_dir).absolute()
    check_file(archive)
    if root.is_symlink() or not root.is_dir() or root.resolve() != root:
        raise unsupported_exc(dir_err)
    archive = archive.resolve()
    journal = reclaim_sidecar_path(archive, journal_suffix)
    lock_path = archive.with_name("." + archive.name + lock_suffix)
    if journal.is_symlink() or (journal.exists() and journal.stat().st_nlink != 1):
        raise CorruptionError("Unsafe recovery sidecar")
    archive_id = identity(archive)

    members, records = prepare_fn(archive, root, archive_id)
    for m in members:
        dest = target_for(root, m.name)
        stage = dest.with_name(dest.name + ".unpack_part")
        if collision_key(dest) in (collision_key(archive), collision_key(journal), collision_key(lock_path)):
            raise CorruptionError("Output collides with archive or recovery sidecar")
        if collision_key(stage) in (collision_key(archive), collision_key(journal), collision_key(lock_path)):
            raise CorruptionError("Staging collides with protected file")
    if root.stat().st_dev != archive_id[0]:
        raise unsupported_exc("Archive and output must be on the same filesystem")
    puncher = puncher or SparsePuncher()
    caps = inspect_fs_capabilities(archive, puncher)
    if not caps["sparse_supported"] or not caps["persistence_supported"]:
        raise unsupported_exc("Sparse or durable writes are unavailable")
    aligned = [
        ((r["offset"] + ALIGN - 1) // ALIGN * ALIGN, (r["offset"] + r["packed_size"]) // ALIGN * ALIGN)
        for r in records
    ]
    if not any(end > start for start, end in aligned):
        raise unsupported_exc("No aligned packed range can be reclaimed")

    resume = journal.exists()
    if resume:
        state = load_manifest(journal)
        if (
            state.get("version") != 1
            or state.get("archive") != str(archive)
            or state.get("root") != str(root)
            or state.get("identity") != archive_id
            or state.get("records") != records
        ):
            raise CorruptionError("Recovery plan or archive identity changed")
        if (
            len(state.get("packed_hashes", [])) != len(records)
            or len(state.get("output_hashes", [])) != len(records)
        ):
            raise CorruptionError("Invalid recovery hashes")
        completed = state.get("completed")
        if not isinstance(completed, int) or isinstance(completed, bool) or not 0 <= completed <= len(records):
            raise CorruptionError("Invalid recovery checkpoint")
    else:
        for m in members:
            dest = target_for(root, m.name)
            stage = dest.with_name(dest.name + ".unpack_part")
            if os.path.lexists(dest) or os.path.lexists(stage):
                raise FileExistsError(dest if os.path.lexists(dest) else stage)
        completed = 0
        packed_hashes, output_hashes = verify_all_fn(archive, archive_id, members, cancel_event)
        state = {
            "version": 1,
            "archive": str(archive),
            "root": str(root),
            "identity": archive_id,
            "records": records,
            "completed": 0,
            "packed_hashes": packed_hashes,
            "output_hashes": output_hashes,
        }
        report = compute_budget(archive, root, records, aligned, puncher, set(), min_headroom)
        report["resume"] = False
        if inspect_only:
            return report
        if not report["fits"]:
            raise OSError(errno.ENOSPC, insufficient_space_msg_fn(report))
        manifest_key()
        stage_manifest_fn(journal, state)

    open_mode = "rb" if (inspect_only or keep_source_ro_during_decode) else "r+b"
    with archive.open(open_mode) as source:
        verify_handle(archive, source, archive_id)
        for i, m in enumerate(members):
            check_cancel(cancel_event)
            off, packed_sz, unp_sz = member_extent_fn(m)
            dest = target_for(root, m.name)
            stage = dest.with_name(dest.name + ".unpack_part")
            if os.path.lexists(stage):
                raise CorruptionError(f"Incomplete staging file needs review: {stage}")
            if i < completed:
                verify_output(dest, unp_sz, state["output_hashes"][i])
            else:
                if hash_range(source, off, packed_sz, cancel_event) != state["packed_hashes"][i]:
                    raise CorruptionError(f"Unprocessed archive {block_label} changed: {m.name}")
                if os.path.lexists(dest):
                    if i != completed:
                        raise CorruptionError(f"Unexpected output: {dest}")
                    verify_output(dest, unp_sz, state["output_hashes"][i])
        if inspect_only:
            existing = {i for i, m in enumerate(members) if target_for(root, m.name).exists()}
            report = compute_budget(archive, root, records, aligned, puncher, existing, min_headroom)
            report["resume"] = True
            return report
        for i, m in enumerate(members):
            check_cancel(cancel_event)
            off, packed_sz, unp_sz = member_extent_fn(m)
            dest = target_for(root, m.name)
            if i >= completed:
                if not dest.exists():
                    needed = ((unp_sz + ALIGN - 1) // ALIGN) * ALIGN + min_headroom
                    if shutil.disk_usage(root).free < needed:
                        raise OSError(errno.ENOSPC, next_space_msg)
                    if hash_range(source, off, packed_sz, cancel_event) != state["packed_hashes"][i]:
                        raise CorruptionError(f"Archive {block_label} changed before extraction")
                    with durable_stage(dest) as output:
                        digest = decode_member_fn(source, m, output, cancel_event)
                        if digest != state["output_hashes"][i]:
                            raise CorruptionError("Output hash mismatch")
                        if hash_range(source, off, packed_sz, cancel_event) != state["packed_hashes"][i]:
                            raise CorruptionError(f"Archive {block_label} changed during extraction")
                verify_output(dest, unp_sz, state["output_hashes"][i])
                state["completed"] = i + 1
                stage_manifest_fn(journal, state)
                completed = i + 1
            start, end = aligned[i]
            for j in range(completed):
                prior = members[j]
                _, _, prior_unp = member_extent_fn(prior)
                verify_output(target_for(root, prior.name), prior_unp, state["output_hashes"][j])
            if end > start:
                verify_handle(archive, source, archive_id)
                for j in range(completed, len(members)):
                    p_off, p_packed, _ = member_extent_fn(members[j])
                    if hash_range(source, p_off, p_packed, cancel_event) != state["packed_hashes"][j]:
                        raise CorruptionError(f"Unprocessed archive {block_label} changed before reclaim")
                verify_handle(archive, source, archive_id)
                ranges = puncher.get_allocated_ranges(archive, start, end - start)
                if ranges:
                    if keep_source_ro_during_decode:
                        with archive.open("r+b") as writable:
                            verify_handle(archive, writable, archive_id)
                            puncher.mark_as_sparse(writable)
                            puncher.punch_hole(writable, start, end - start)
                            sync_file(writable.fileno())
                    else:
                        puncher.mark_as_sparse(source)
                        puncher.punch_hole(source, start, end - start)
                        sync_file(source.fileno())
                    if puncher.get_allocated_ranges(archive, start, end - start):
                        raise OSError("Filesystem did not release the requested range")
                    if saved_cb:
                        saved_cb(
                            sum(max(0, min(end, off_r + length) - max(start, off_r)) for off_r, length in ranges)
                        )
            if progress_cb:
                progress_cb(m.name, i + 1, len(members))
    return len(members)
