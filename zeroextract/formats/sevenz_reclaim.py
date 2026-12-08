"""Opt-in, independently verified 7z block reclamation (restricted subset).

The archive is intentionally left with holes. Its sidecar is required for
recovery and must not be removed while the recovered outputs are needed.
"""
from __future__ import annotations

import errno
from contextlib import contextmanager
import hashlib
import os
import secrets
import stat
from pathlib import Path
import shutil
import sys

from zeroextract.formats.external import validate_external_targets
from zeroextract.formats.rar_store import (inspect_fs_capabilities, load_manifest,
    manifest_key, stage_manifest, target_for)
from zeroextract.formats.sevenz_index import Unsupported7z, decode_stream, read_archive_index
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import sync_file, sync_parent
from zeroextract.safety.paths import collision_key

ALIGN = 65536
CUSHION = 1024 * 1024


def _identity(path):
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_size]


def _verify_handle(path, handle, expected=None):
    st = os.fstat(handle.fileno())
    current = path.stat()
    identity = [st.st_dev, st.st_ino, st.st_size]
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or path.is_symlink() or
            identity != [current.st_dev, current.st_ino, current.st_size] or
            (expected is not None and identity != expected)):
        raise CorruptionError(f'File identity changed: {path}')
    return identity


def _verify_output(path, size, digest):
    with path.open('rb') as handle:
        identity = _verify_handle(path, handle)
        if identity[2] != size or _hash_range(handle, 0, size) != digest:
            raise CorruptionError(f'Output changed: {path}')
        _verify_handle(path, handle, identity)


def _hash_range(f, offset, size, cancel=None):
    f.seek(offset)
    digest = hashlib.sha256()
    while size:
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Extraction cancelled')
        data = f.read(min(size, 1024 * 1024))
        if not data:
            raise CorruptionError('Short archive stream')
        digest.update(data)
        size -= len(data)
    return digest.hexdigest()


@contextmanager
def _durable_stage(target):
    """Exclusive publication, including write-through rename on Windows."""
    stage = target.with_name('.zeroextract-' + secrets.token_hex(16) + '.unpack_part')
    with stage.open('xb') as out:
        try:
            yield out
            out.flush()
            sync_file(out.fileno())
        except BaseException:
            out.close()
            if stage.exists():
                stage.unlink()
            raise
    if os.name == 'nt':
        import ctypes
        move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        move.restype = ctypes.c_int
        if not move(str(stage), str(target), 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.link(stage, target)
        stage.unlink()
        sync_parent(target)


class _Hasher:
    def __init__(self, out=None):
        self.digest = hashlib.sha256()
        self.out = out

    def write(self, data):
        count = len(data) if self.out is None else self.out.write(data)
        self.digest.update(data[:count])
        return count


def _record(member):
    s = member.stream
    return {'name': member.name, 'offset': s.offset, 'packed_size': s.packed_size,
            'size': s.size, 'crc32': s.crc32, 'method': s.method.hex(),
            'properties': s.properties.hex()}


def _check_file(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise CorruptionError(f'Unsafe file or link: {path}')


def _check_cancel(event):
    if event is not None and event.is_set():
        raise InterruptedError('Extraction cancelled')


def reclaim_journal_path(archive_path):
    """Return the recovery sidecar path for an archive."""
    archive = Path(archive_path).absolute().resolve()
    return archive.with_name('.' + archive.name + '.7z-reclaim-journal.json')


def _budget(archive, root, records, aligned, puncher, existing, headroom):
    """Simulate ordered allocations and only currently allocated reclaim ranges."""
    used = peak = reclaimed = 0
    for i, (record, (start, end)) in enumerate(zip(records, aligned)):
        if i not in existing:
            used += ((record['size'] + ALIGN - 1) // ALIGN) * ALIGN
            peak = max(peak, used)
        if end > start:
            ranges = puncher.get_allocated_ranges(archive, start, end - start)
            freed = min(end - start, sum(max(0, min(end, off + length) - max(start, off))
                                         for off, length in ranges))
            reclaimed += freed
            used -= freed
    available = shutil.disk_usage(root).free
    needed = peak + headroom
    return {'required_bytes': needed, 'available_bytes': available,
            'estimated_reclaim_bytes': reclaimed, 'fits': available >= needed,
            'members': len(records),
            'total_output_bytes': sum(record['size'] for record in records)}


def _extract_reclaim(archive_path, output_dir, *, cancel_event=None, progress_cb=None,
                    saved_cb=None, puncher=None, min_headroom=CUSHION, _inspect_only=False):
    """Extract a narrowly supported archive and reclaim complete packed blocks.

    Requires at least two nonempty independent regular files with flat names,
    an existing output directory on the archive filesystem and sparse support.
    Raises Unsupported7z before starting for unsupported layouts. Output and
    compressed block hashes are recorded in a durable authenticated sidecar.
    The sidecar and published outputs are needed for safe restart. The source
    archive is permanently altered; call only after explicit user consent.
    """
    if not isinstance(min_headroom, int) or isinstance(min_headroom, bool) or min_headroom < 0:
        raise ValueError('min_headroom must be a nonnegative integer')
    if not (sys.platform == 'win32' or sys.platform.startswith('linux')):
        raise Unsupported7z('Sparse 7z reclamation supports Windows and Linux only')
    archive = Path(archive_path).absolute()
    root = Path(output_dir).absolute()
    _check_file(archive)
    if root.is_symlink() or not root.is_dir() or root.resolve() != root:
        raise Unsupported7z('An existing, non-redirected output directory is required')
    archive = archive.resolve()
    journal = reclaim_journal_path(archive)
    lock_path = archive.with_name('.' + archive.name + '.7z-reclaim.lock')
    if journal.is_symlink() or (journal.exists() and journal.stat().st_nlink != 1):
        raise CorruptionError('Unsafe recovery sidecar')
    archive_id = _identity(archive)
    members = read_archive_index(archive)
    if _identity(archive) != archive_id:
        raise CorruptionError('Archive changed while reading index')
    if len(members) < 2 or any(m.is_dir or m.stream is None or m.stream.size <= 0 or
                               '/' in m.name or '\\' in m.name for m in members):
        raise Unsupported7z('Reclamation requires multiple independent flat files')
    validate_external_targets(members, root, target_for)
    records = [_record(m) for m in members]
    for m in members:
        dest = target_for(root, m.name)
        if collision_key(dest) in (collision_key(archive), collision_key(journal), collision_key(lock_path)):
            raise CorruptionError('Output collides with archive or recovery sidecar')
        if collision_key(dest.with_name(dest.name + '.unpack_part')) in (collision_key(archive), collision_key(journal), collision_key(lock_path)):
            raise CorruptionError('Staging collides with protected file')
    if root.stat().st_dev != archive_id[0]:
        raise Unsupported7z('Archive and output must be on the same filesystem')
    puncher = puncher or SparsePuncher()
    caps = inspect_fs_capabilities(archive, puncher)
    if not caps['sparse_supported'] or not caps['persistence_supported']:
        raise Unsupported7z('Sparse or durable writes are unavailable')
    aligned = [((r['offset'] + ALIGN - 1) // ALIGN * ALIGN,
                (r['offset'] + r['packed_size']) // ALIGN * ALIGN) for r in records]
    if not any(end > start for start, end in aligned):
        raise Unsupported7z('No aligned packed range can be reclaimed')

    resume = journal.exists()
    if resume:
        state = load_manifest(journal)
        if (state.get('version') != 1 or state.get('archive') != str(archive) or
            state.get('root') != str(root) or state.get('identity') != archive_id or
            state.get('records') != records):
            raise CorruptionError('Recovery plan or archive identity changed')
        if len(state.get('packed_hashes', [])) != len(records) or len(state.get('output_hashes', [])) != len(records):
            raise CorruptionError('Invalid recovery hashes')
        completed = state.get('completed')
        if not isinstance(completed, int) or not 0 <= completed <= len(records):
            raise CorruptionError('Invalid recovery checkpoint')
    else:
        for m in members:
            dest = target_for(root, m.name)
            stage = dest.with_name(dest.name + '.unpack_part')
            if os.path.lexists(dest) or os.path.lexists(stage):
                raise FileExistsError(dest if os.path.lexists(dest) else stage)
        completed = 0
        state = {'version': 1, 'archive': str(archive), 'root': str(root),
                 'identity': archive_id, 'records': records, 'completed': 0,
                 'packed_hashes': [], 'output_hashes': []}
        # Verify every block before any reclamation; metadata CRC is not authentication.
        with archive.open('rb') as source:
            _verify_handle(archive, source, archive_id)
            for member in members:
                _check_cancel(cancel_event)
                state['packed_hashes'].append(_hash_range(source, member.stream.offset, member.stream.packed_size, cancel_event))
                sink = _Hasher()
                try:
                    decode_stream(source, member.stream, sink, cancel_event=cancel_event)
                except Unsupported7z as exc:
                    raise CorruptionError(f'Invalid 7z stream: {member.name}') from exc
                state['output_hashes'].append(sink.digest.hexdigest())
            _verify_handle(archive, source, archive_id)
        report = _budget(archive, root, records, aligned, puncher, set(), min_headroom)
        report['resume'] = False
        if _inspect_only:
            return report
        if not report['fits']:
            raise OSError(errno.ENOSPC, f"7z reclamation needs at least {report['required_bytes']} free bytes")
        manifest_key()
        stage_manifest(journal, state)

    # Verify all durable outputs and all still-needed input before touching any more bytes.
    with archive.open('rb' if _inspect_only else 'r+b') as source:
        _verify_handle(archive, source, archive_id)
        for i, member in enumerate(members):
            _check_cancel(cancel_event)
            dest = target_for(root, member.name)
            stage = dest.with_name(dest.name + '.unpack_part')
            if os.path.lexists(stage):
                raise CorruptionError(f'Incomplete staging file needs review: {stage}')
            if i < completed:
                _verify_output(dest, member.stream.size, state['output_hashes'][i])
            else:
                if _hash_range(source, member.stream.offset, member.stream.packed_size, cancel_event) != state['packed_hashes'][i]:
                    raise CorruptionError(f'Unprocessed archive block changed: {member.name}')
                if os.path.lexists(dest):
                    # Publication may have reached disk immediately before a crash.
                    if i != completed:
                        raise CorruptionError(f'Unexpected output: {dest}')
                    _verify_output(dest, member.stream.size, state['output_hashes'][i])
        if _inspect_only:
            existing = {i for i, member in enumerate(members)
                        if target_for(root, member.name).exists()}
            report = _budget(archive, root, records, aligned, puncher, existing, min_headroom)
            report['resume'] = True
            return report
        for i, member in enumerate(members):
            _check_cancel(cancel_event)
            dest = target_for(root, member.name)
            s = member.stream
            if i >= completed:
                if not dest.exists():
                    needed = ((s.size + ALIGN - 1) // ALIGN) * ALIGN + min_headroom
                    if shutil.disk_usage(root).free < needed:
                        raise OSError(errno.ENOSPC, 'Insufficient space for the next 7z block')
                    if _hash_range(source, s.offset, s.packed_size, cancel_event) != state['packed_hashes'][i]:
                        raise CorruptionError('Archive block changed before extraction')
                    with _durable_stage(dest) as output:
                        sink = _Hasher(output)
                        try:
                            decode_stream(source, s, sink, cancel_event=cancel_event)
                        except Unsupported7z as exc:
                            raise CorruptionError(f'Invalid 7z data: {member.name}') from exc
                        if sink.digest.hexdigest() != state['output_hashes'][i]:
                            raise CorruptionError('Output hash mismatch')
                        if _hash_range(source, s.offset, s.packed_size, cancel_event) != state['packed_hashes'][i]:
                            raise CorruptionError('Archive block changed during extraction')
                _verify_output(dest, s.size, state['output_hashes'][i])
                state['completed'] = i + 1
                stage_manifest(journal, state)
                completed = i + 1
            # The durable completed checkpoint is also the idempotent punch intent.
            start, end = aligned[i]
            for j in range(completed):
                prior = members[j]
                _verify_output(target_for(root, prior.name), prior.stream.size, state['output_hashes'][j])
            if end > start:
                _verify_handle(archive, source, archive_id)
                for j in range(completed, len(members)):
                    pending = members[j].stream
                    if _hash_range(source, pending.offset, pending.packed_size, cancel_event) != state['packed_hashes'][j]:
                        raise CorruptionError('Unprocessed archive block changed before reclaim')
                _verify_handle(archive, source, archive_id)
                ranges = puncher.get_allocated_ranges(archive, start, end - start)
                if ranges:
                    puncher.mark_as_sparse(source)
                    puncher.punch_hole(source, start, end - start)
                    sync_file(source.fileno())
                    if puncher.get_allocated_ranges(archive, start, end - start):
                        raise OSError('Filesystem did not release the requested range')
                    if saved_cb:
                        saved_cb(sum(max(0, min(end, off + length) - max(start, off)) for off, length in ranges))
            if progress_cb:
                progress_cb(member.name, i + 1, len(members))
    return len(members)


def inspect_reclaim(archive_path, output_dir, *, cancel_event=None, puncher=None, min_headroom=CUSHION):
    """Verify input and return read-only budget and resume information.

    The result contains required_bytes, available_bytes, estimated_reclaim_bytes,
    resume, fits and members. Budget values are conservative estimates, not a
    reservation; free space and filesystem behavior can change before extraction.
    """
    return _extract_reclaim(archive_path, output_dir, cancel_event=cancel_event,
                            puncher=puncher, min_headroom=min_headroom, _inspect_only=True)


@contextmanager
def _operation_lock(archive):
    """Serialize reclaimers even before a recovery manifest exists."""
    lock = archive.with_name('.' + archive.name + '.7z-reclaim.lock')
    if lock.is_symlink():
        raise CorruptionError('Unsafe reclaim lock')
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(lock, flags, 0o600)
    try:
        st = os.fstat(fd)
        path_st = lock.stat()
        if st.st_nlink != 1 or (st.st_dev, st.st_ino) != (path_st.st_dev, path_st.st_ino):
            raise CorruptionError('Unsafe reclaim lock identity')
        if os.name == 'nt':
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise CorruptionError('Another 7z reclaim operation is active') from exc
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise CorruptionError('Another 7z reclaim operation is active') from exc
        yield
    finally:
        os.close(fd)


def extract_reclaim(archive_path, output_dir, *, cancel_event=None, progress_cb=None,
                    saved_cb=None, puncher=None, min_headroom=CUSHION):
    """Perform explicit destructive reclamation, serialized by archive lock."""
    archive = Path(archive_path).absolute()
    _check_file(archive)
    archive = archive.resolve()
    with _operation_lock(archive):
        return _extract_reclaim(archive, output_dir, cancel_event=cancel_event,
                                progress_cb=progress_cb, saved_cb=saved_cb, puncher=puncher,
                                min_headroom=min_headroom)
