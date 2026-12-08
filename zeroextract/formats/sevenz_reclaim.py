"""Opt-in, independently verified 7z block reclamation (restricted subset).

The archive is intentionally left with holes. Its sidecar is required for
recovery and must not be removed while the recovered outputs are needed.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from zeroextract.formats.external import validate_external_targets
from zeroextract.formats.rar_store import stage_manifest, target_for
from zeroextract.formats.reclaim_common import (
    ALIGN,
    CUSHION,
    check_cancel as _check_cancel,
    check_file as _check_file,
    compute_budget as _budget,
    durable_stage as _durable_stage,
    hash_range as _hash_range,
    identity as _identity,
    operation_lock,
    reclaim_sidecar_path,
    run_reclaim,
    verify_handle as _verify_handle,
    verify_output as _verify_output,
)
from zeroextract.formats.sevenz_index import Unsupported7z, decode_stream, read_archive_index
from zeroextract.safety.exceptions import CorruptionError

_JOURNAL_SUFFIX = ".7z-reclaim-journal.json"
_LOCK_SUFFIX = ".7z-reclaim.lock"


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
    return {
        "name": member.name,
        "offset": s.offset,
        "packed_size": s.packed_size,
        "size": s.size,
        "crc32": s.crc32,
        "method": s.method.hex(),
        "properties": s.properties.hex(),
    }


def reclaim_journal_path(archive_path):
    """Return the recovery sidecar path for an archive."""
    return reclaim_sidecar_path(archive_path, _JOURNAL_SUFFIX)


def _prepare(archive: Path, root: Path, archive_id):
    members = read_archive_index(archive)
    if _identity(archive) != archive_id:
        raise CorruptionError("Archive changed while reading index")
    if len(members) < 2 or any(
        m.is_dir or m.stream is None or m.stream.size <= 0 or "/" in m.name or "\\" in m.name
        for m in members
    ):
        raise Unsupported7z("Reclamation requires multiple independent flat files")
    validate_external_targets(members, root, target_for)
    return members, [_record(m) for m in members]


def _verify_all(archive: Path, archive_id, members, cancel_event):
    packed_hashes = []
    output_hashes = []
    # Verify every block before any reclamation; metadata CRC is not authentication.
    with archive.open("rb") as source:
        _verify_handle(archive, source, archive_id)
        for member in members:
            _check_cancel(cancel_event)
            packed_hashes.append(
                _hash_range(source, member.stream.offset, member.stream.packed_size, cancel_event)
            )
            sink = _Hasher()
            try:
                decode_stream(source, member.stream, sink, cancel_event=cancel_event)
            except Unsupported7z as exc:
                raise CorruptionError(f"Invalid 7z stream: {member.name}") from exc
            output_hashes.append(sink.digest.hexdigest())
        _verify_handle(archive, source, archive_id)
    return packed_hashes, output_hashes


def _decode_member(source, member, output, cancel_event) -> str:
    sink = _Hasher(output)
    try:
        decode_stream(source, member.stream, sink, cancel_event=cancel_event)
    except Unsupported7z as exc:
        raise CorruptionError(f"Invalid 7z data: {member.name}") from exc
    return sink.digest.hexdigest()


def _extract_reclaim(
    archive_path,
    output_dir,
    *,
    cancel_event=None,
    progress_cb=None,
    saved_cb=None,
    puncher=None,
    min_headroom=CUSHION,
    _inspect_only=False,
):
    """Extract a narrowly supported archive and reclaim complete packed blocks."""
    return run_reclaim(
        archive_path,
        output_dir,
        journal_suffix=_JOURNAL_SUFFIX,
        lock_suffix=_LOCK_SUFFIX,
        unsupported_exc=Unsupported7z,
        platform_err="Sparse 7z reclamation supports Windows and Linux only",
        dir_err="An existing, non-redirected output directory is required",
        prepare_fn=_prepare,
        verify_all_fn=_verify_all,
        decode_member_fn=_decode_member,
        member_extent_fn=lambda m: (m.stream.offset, m.stream.packed_size, m.stream.size),
        stage_manifest_fn=lambda path, state: stage_manifest(path, state),
        keep_source_ro_during_decode=False,
        insufficient_space_msg_fn=lambda r: f"7z reclamation needs at least {r['required_bytes']} free bytes",
        next_space_msg="Insufficient space for the next 7z block",
        block_label="block",
        cancel_event=cancel_event,
        progress_cb=progress_cb,
        saved_cb=saved_cb,
        puncher=puncher,
        min_headroom=min_headroom,
        inspect_only=_inspect_only,
    )


def inspect_reclaim(archive_path, output_dir, *, cancel_event=None, puncher=None, min_headroom=CUSHION):
    """Verify input and return read-only budget and resume information."""
    return _extract_reclaim(
        archive_path,
        output_dir,
        cancel_event=cancel_event,
        puncher=puncher,
        min_headroom=min_headroom,
        _inspect_only=True,
    )


def _operation_lock(archive):
    """Serialize reclaimers even before a recovery manifest exists."""
    return operation_lock(archive, _LOCK_SUFFIX, "Another 7z reclaim operation is active")


def extract_reclaim(
    archive_path,
    output_dir,
    *,
    cancel_event=None,
    progress_cb=None,
    saved_cb=None,
    puncher=None,
    min_headroom=CUSHION,
):
    """Perform explicit destructive reclamation, serialized by archive lock."""
    archive = Path(archive_path).absolute()
    _check_file(archive)
    archive = archive.resolve()
    with _operation_lock(archive):
        return _extract_reclaim(
            archive,
            output_dir,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            saved_cb=saved_cb,
            puncher=puncher,
            min_headroom=min_headroom,
        )
