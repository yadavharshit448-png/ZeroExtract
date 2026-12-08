"""Verified, source-preserving extraction for a strict subset of 7z archives."""
from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import os
from pathlib import Path
import shutil
from typing import Callable, Optional

from zeroextract.formats.external import validate_external_targets
from zeroextract.formats.rar_store import target_for
from zeroextract.formats.sevenz_index import Member, Unsupported7z, decode_stream, read_archive_index
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.paths import collision_key
from zeroextract.safety.publish import staged_new_file


@dataclass(frozen=True)
class Native7zPlan:
    archive: Path
    output_dir: Path
    members: tuple[Member, ...]
    total_size: int
    packed_size: int
    source_identity: tuple[int, int, int, int]


def _identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def _existing(path):
    while not path.exists():
        if path.parent == path:
            raise FileNotFoundError(path)
        path = path.parent
    return path


def plan_native(
    archive_path, output_dir, *, check_output_collisions: bool = True, check_disk_space: bool = True,
) -> Native7zPlan:
    """Inspect the supported 7z subset and validate destinations without writes."""
    archive = Path(archive_path).absolute()
    if archive.is_symlink() or not archive.is_file():
        raise CorruptionError('Archive must be a regular file, not a link')
    archive = archive.resolve()
    root = Path(output_dir).absolute()
    if root.is_symlink():
        raise CorruptionError('Output directory cannot be a link')
    root = root.resolve()
    before = _identity(archive.stat())
    members = tuple(read_archive_index(archive))
    after = _identity(archive.stat())
    if before != after:
        raise CorruptionError('Archive changed while reading metadata')
    validate_external_targets(members, root, target_for)
    archive_key = collision_key(archive)
    for member in members:
        dest = target_for(root, member.name)
        stage = dest.with_name(dest.name + '.unpack_part')
        if collision_key(dest) == archive_key or (not member.is_dir and collision_key(stage) == archive_key):
            raise CorruptionError('Output would overwrite the source archive')
        if check_output_collisions:
            if member.is_dir:
                if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
                    raise FileExistsError(dest)
            elif os.path.lexists(dest) or os.path.lexists(stage):
                raise FileExistsError(dest if os.path.lexists(dest) else stage)
        stream = member.stream
        if stream and stream.method == b'\x21':
            prop = stream.properties[0]
            dictionary = 0xffffffff if prop == 40 else (2 | (prop & 1)) << (prop // 2 + 11)
            if dictionary > 256 * 1024 * 1024:
                raise Unsupported7z('LZMA2 dictionary exceeds safety limit')
        if stream and stream.method == b'\x03\x01\x01':
            prop = stream.properties[0]
            if int.from_bytes(stream.properties[1:], 'little') > 256 * 1024 * 1024 or prop % 9 + (prop // 9) % 5 > 4:
                raise Unsupported7z('LZMA properties exceed safety limit')
    total = sum(m.stream.size for m in members if m.stream is not None)
    packed = sum(m.stream.packed_size for m in members if m.stream is not None)
    existing = _existing(root)
    if not existing.is_dir():
        raise NotADirectoryError(existing)
    if check_disk_space and shutil.disk_usage(existing).free < total:
        raise OSError(errno.ENOSPC, f'Native 7z extraction requires {total} output bytes')
    return Native7zPlan(archive, root, members, total, packed, before)


def verify_native(plan: Native7zPlan) -> None:
    """Verify every supported stream without writing output."""
    class _Discard:
        @staticmethod
        def write(data: bytes) -> int:
            return len(data)

    sink = _Discard()
    with plan.archive.open("rb") as source:
        if _identity(os.fstat(source.fileno())) != plan.source_identity:
            raise CorruptionError("Archive changed before verification")
        for member in plan.members:
            if member.stream is None:
                continue
            try:
                decode_stream(source, member.stream, sink)
            except Unsupported7z as exc:
                raise CorruptionError(f"Invalid 7z data for {member.name}: {exc}") from exc
        if _identity(os.fstat(source.fileno())) != plan.source_identity:
            raise CorruptionError("Archive changed during verification")


class _HashWriter:
    def __init__(self, output):
        self.output = output
        self.digest = hashlib.sha256()

    def write(self, data):
        count = self.output.write(data)
        self.digest.update(data[:count])
        return count


def extract_native(archive_path, output_dir, *, cancel_event=None,
                   progress_cb: Optional[Callable] = None,
                   on_member_committed: Optional[Callable] = None) -> int:
    """Extract supported streams and retain the archive.

    progress_cb(name, cumulative_bytes, total_output_bytes, total_packed_bytes)
    is invoked during decompression. on_member_committed(name, size, crc32,
    sha256_hex) runs after exclusive durable publication. Existing output is
    never overwritten. Unsupported7z is raised only before creating output.
    An interrupted run retains the source and previously published members;
    automatic resumption is not supported by this worker.
    """
    plan = plan_native(archive_path, output_dir)
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError('Extraction cancelled')
    done = 0
    files = 0
    with plan.archive.open('rb') as source:
        if _identity(os.fstat(source.fileno())) != plan.source_identity:
            raise CorruptionError('Archive changed before extraction')
        plan.output_dir.mkdir(parents=True, exist_ok=True)
        for member in plan.members:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError('Extraction cancelled')
            dest = target_for(plan.output_dir, member.name)
            if member.is_dir:
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Recheck after directory creation in case a path was redirected.
            dest = target_for(plan.output_dir, member.name)
            stream = member.stream
            size = stream.size if stream is not None else 0
            crc = stream.crc32 if stream is not None else 0
            def advance(count):
                nonlocal done
                done += count
                if progress_cb:
                    progress_cb(member.name, done, plan.total_size, plan.packed_size)
            try:
                with staged_new_file(dest) as stage:
                    writer = _HashWriter(stage)
                    if stream is not None:
                        decode_stream(source, stream, writer, cancel_event=cancel_event, progress_cb=advance)
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError('Extraction cancelled')
                    if _identity(os.fstat(source.fileno())) != plan.source_identity:
                        raise CorruptionError('Archive changed during extraction')
                    digest = writer.digest.hexdigest()
            except Unsupported7z as exc:
                raise CorruptionError(f'Invalid 7z data for {member.name}: {exc}') from exc
            files += 1
            if on_member_committed:
                on_member_committed(member.name, size, crc, digest)
    return files
