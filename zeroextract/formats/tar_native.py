"""Source-preserving, streaming extraction of regular TAR-family archives."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import bz2
import gzip
import lzma
import errno
import hashlib
import os
from pathlib import Path
import shutil
import tarfile
import zlib

from zeroextract.formats.external import validate_external_targets
from zeroextract.formats.rar_store import target_for
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.paths import collision_key
from zeroextract.safety.publish import staged_new_file

_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class TarMember:
    name: str
    size: int
    is_dir: bool


@dataclass(frozen=True)
class TarPlan:
    archive: Path
    output_dir: Path
    members: tuple[TarMember, ...]
    total_size: int
    packed_size: int
    source_identity: tuple[int, int, int, int]


def _identity(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _member(info):
    # Common tar writers prefix names with './' and append '/' to directories.
    name = info.name
    while name.startswith('./'):
        name = name[2:]
    if info.isdir():
        name = name.rstrip('/')
        if name in ('', '.') and info.name in ('.', './'):
            return None
    if not (info.isfile() or info.isdir()) or info.issparse():
        raise CorruptionError(f'Unsupported TAR member type: {info.name}')
    if info.size < 0 or (info.isdir() and info.size != 0):
        raise CorruptionError(f'Invalid TAR member size: {info.name}')
    return TarMember(name, info.size, info.isdir())


def _iter_tar(tar):
    while True:
        info = tar.next()
        # TarFile otherwise retains every TarInfo, duplicating our plan in memory.
        tar.members.clear()
        if info is None:
            break
        yield info


def _drain(tar, cancel_event=None):
    # Drive compressed streams to EOF so gzip/xz/bzip2 trailer checks are performed.
    while tar.fileobj.read(_CHUNK):
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError('Extraction cancelled')


@contextmanager
def _open_tar(source):
    # tarfile's gzip streaming decoder does not validate the gzip trailer.
    # Use the dedicated stdlib decoders to verify their checksums at EOF.
    signature = source.read(6)
    source.seek(0)
    with ExitStack() as stack:
        if signature.startswith(b'\x1f\x8b'):
            decoded = stack.enter_context(gzip.GzipFile(fileobj=source, mode='rb'))
        elif signature.startswith(b'BZh'):
            decoded = stack.enter_context(bz2.BZ2File(source, mode='rb'))
        elif signature.startswith(b'\xfd7zXZ\x00'):
            decoded = stack.enter_context(lzma.LZMAFile(source, mode='rb'))
        else:
            decoded = source
        tar = stack.enter_context(tarfile.open(fileobj=decoded, mode='r|'))
        yield tar


def plan_tar(archive_path, output_dir, *, check_output_collisions=True, cancel_event=None):
    """Read and validate the complete archive without creating files.

    total_size is the sum of logical file sizes: all output is retained, and the
    source is never reclaimed. No free-space check is performed during planning.
    """
    archive = Path(archive_path).absolute()
    if archive.is_symlink() or not archive.is_file():
        raise CorruptionError('Archive must be a regular file, not a link')
    archive = archive.resolve()
    root = Path(output_dir).absolute()
    if root.is_symlink():
        raise CorruptionError('Output directory cannot be a link')
    root = root.resolve()
    before = _identity(archive.stat())
    members = []
    try:
        with archive.open('rb') as source, _open_tar(source) as tar:
            for info in _iter_tar(tar):
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError('Extraction cancelled')
                member = _member(info)
                if member is not None:
                    members.append(member)
            _drain(tar, cancel_event)
            if _identity(os.fstat(source.fileno())) != before:
                raise CorruptionError('Archive changed while reading metadata')
    except InterruptedError:
        raise
    except (tarfile.TarError, EOFError, OSError, ValueError, zlib.error, lzma.LZMAError) as exc:
        raise CorruptionError(f'Invalid TAR archive: {exc}') from exc
    validate_external_targets(members, root, target_for)
    archive_key = collision_key(archive)
    for member in members:
        dest = target_for(root, member.name)
        stage = dest.with_name(dest.name + '.unpack_part')
        if collision_key(dest) == archive_key or (not member.is_dir and collision_key(stage) == archive_key):
            raise CorruptionError('Output would overwrite the source archive')
        if check_output_collisions:
            if member.is_dir:
                if dest.is_symlink() or (os.path.lexists(dest) and not dest.is_dir()):
                    raise FileExistsError(dest)
            elif os.path.lexists(dest) or os.path.lexists(stage):
                raise FileExistsError(dest if os.path.lexists(dest) else stage)
    existing = root
    while not existing.exists():
        if existing.parent == existing:
            raise FileNotFoundError(existing)
        existing = existing.parent
    if not existing.is_dir():
        raise NotADirectoryError(existing)
    return TarPlan(archive, root, tuple(members), sum(m.size for m in members if not m.is_dir), before[2], before)


def extract_tar(archive_path, output_dir, *, cancel_event=None, progress_cb=None, on_member_committed=None):
    """Extract regular files and directories; retain source and never replace output.

    Progress receives (name, cumulative_bytes, total_bytes, archive_bytes).
    A failure keeps previously published files; the current staging file is removed.
    TAR has no per-file data checksum, so committed data cannot be independently
    authenticated against the archive. Compression stream integrity is checked.
    """
    plan = plan_tar(archive_path, output_dir, cancel_event=cancel_event)
    existing = plan.output_dir
    while not existing.exists():
        existing = existing.parent
    free = shutil.disk_usage(existing).free
    if free < plan.total_size:
        raise OSError(errno.ENOSPC, f'TAR extraction requires {plan.total_size} output bytes; {free} available')
    def cancelled():
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError('Extraction cancelled')
    cancelled()
    done = files = 0
    try:
        with plan.archive.open('rb') as source, _open_tar(source) as tar:
            if _identity(os.fstat(source.fileno())) != plan.source_identity:
                raise CorruptionError('Archive changed before extraction')
            plan.output_dir.mkdir(parents=True, exist_ok=True)
            index = 0
            for info in _iter_tar(tar):
                cancelled()
                member = _member(info)
                if member is None:
                    continue
                if index >= len(plan.members) or member != plan.members[index]:
                    raise CorruptionError('Archive contents changed after inspection')
                index += 1
                dest = target_for(plan.output_dir, member.name)
                if member.is_dir:
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest = target_for(plan.output_dir, member.name)
                src = tar.extractfile(info)
                if src is None:
                    raise CorruptionError(f'Cannot read TAR member: {member.name}')
                digest = hashlib.sha256()
                crc = 0
                count = 0
                with src, staged_new_file(dest) as output:
                    while True:
                        cancelled()
                        block = src.read(_CHUNK)
                        if not block:
                            break
                        output.write(block)
                        digest.update(block)
                        crc = zlib.crc32(block, crc)
                        count += len(block)
                        done += len(block)
                        if progress_cb:
                            progress_cb(member.name, done, plan.total_size, plan.packed_size)
                    if count != member.size:
                        raise CorruptionError(f'Truncated TAR member: {member.name}')
                    cancelled()
                    if _identity(os.fstat(source.fileno())) != plan.source_identity:
                        raise CorruptionError('Archive changed during extraction')
                files += 1
                if on_member_committed:
                    on_member_committed(member.name, count, crc & 0xffffffff, digest.hexdigest())
            if index != len(plan.members):
                raise CorruptionError('Archive contents changed after inspection')
            _drain(tar, cancel_event)
            if _identity(os.fstat(source.fileno())) != plan.source_identity:
                raise CorruptionError('Archive changed during extraction')
    except (tarfile.TarError, EOFError, zlib.error, lzma.LZMAError) as exc:
        raise CorruptionError(f'Invalid TAR archive: {exc}') from exc
    return files
