"""Opt-in RAR5 independent-member reclamation with durable recovery.

Only non-solid, single-volume, unencrypted archives without Quick Open are
supported. The archive is permanently altered; retain the sidecar and outputs.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import zlib

from zeroextract.formats.external import _decoder_process, validate_external_targets
from zeroextract.formats.rar5_index import UnsupportedRar5, scan_rar5
from zeroextract.formats.rar_sparse import RarSparseExtractor
from zeroextract.formats.rar_store import stage_manifest, target_for
from zeroextract.formats.reclaim_common import (
    CUSHION,
    check_cancel as _check_cancel,
    check_file as _check_file,
    hash_range as _hash_range,
    operation_lock,
    reclaim_sidecar_path,
    run_reclaim,
    verify_handle as _verify_handle,
)
from zeroextract.safety.exceptions import CorruptionError

_JOURNAL_SUFFIX = ".rar5-reclaim-journal.json"
_LOCK_SUFFIX = ".rar5-reclaim.lock"


def reclaim_journal_path(archive_path):
    """Return the recovery sidecar path for a RAR5 archive."""
    return reclaim_sidecar_path(archive_path, _JOURNAL_SUFFIX)


def _record(member):
    return {
        "name": member.name,
        "offset": member.offset,
        "packed_size": member.packed_size,
        "size": member.unpacked_size,
        "crc32": member.crc32,
    }


def _decode(decoder, archive, member, out, cancel):
    digest = hashlib.sha256()
    crc = count = 0
    cmd = [decoder, "p", "-inul", "-p-", "--", str(archive), member.name]
    with _decoder_process(cmd, cancel) as (proc, _errors):
        while True:
            chunk = proc.stdout.read1(1024 * 1024)
            if not chunk:
                break
            _check_cancel(cancel)
            count += len(chunk)
            if count > member.unpacked_size:
                raise CorruptionError("Decoder exceeded declared member size")
            digest.update(chunk)
            crc = zlib.crc32(chunk, crc)
            if out is not None and out.write(chunk) != len(chunk):
                raise OSError("Short output write")
        code = proc.wait()
        _check_cancel(cancel)
        if code or count != member.unpacked_size or (crc & 0xFFFFFFFF) != member.crc32:
            raise CorruptionError("RAR decoder failure or member checksum mismatch: " + member.name)
    return digest.hexdigest()


def _operation_lock(archive):
    """Serialize RAR5 reclaimers even before a recovery manifest exists."""
    return operation_lock(archive, _LOCK_SUFFIX, "Another RAR5 reclaim operation is active")


def _prepare(archive: Path, root: Path, archive_id):
    with archive.open("rb") as source:
        _verify_handle(archive, source, archive_id)
        members = scan_rar5(source)
        _verify_handle(archive, source, archive_id)
    # Restrict to plain ASCII names to ensure UnRAR's selection is unambiguous,
    # including across case folding, wildcard and command option handling.
    if len(members) < 2 or any(
        m.is_dir
        or not m.unpacked_size
        or not m.packed_size
        or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", m.name)
        or m.name.endswith((" ", "."))
        for m in members
    ):
        raise UnsupportedRar5("Requires multiple nonempty independent flat files with simple names")
    validate_external_targets(members, root, target_for)
    return members, [_record(m) for m in members]


def _run(
    archive_path,
    output_dir,
    *,
    cancel_event=None,
    progress_cb=None,
    saved_cb=None,
    puncher=None,
    min_headroom=CUSHION,
    inspect_only=False,
    decoder=None,
):
    archive_resolved = Path(archive_path).absolute().resolve()
    resolved_decoder = decoder or RarSparseExtractor(str(archive_resolved)).unrar_bin

    def _verify_all(archive: Path, archive_id, members, cancel):
        packed_hashes = []
        output_hashes = []
        with archive.open("rb") as source:
            _verify_handle(archive, source, archive_id)
            for m in members:
                _check_cancel(cancel)
                packed_hashes.append(_hash_range(source, m.offset, m.packed_size, cancel))
                output_hashes.append(_decode(resolved_decoder, archive, m, None, cancel))
                if _hash_range(source, m.offset, m.packed_size, cancel) != packed_hashes[-1]:
                    raise CorruptionError("Archive changed while validating")
            _verify_handle(archive, source, archive_id)
        return packed_hashes, output_hashes

    return run_reclaim(
        archive_path,
        output_dir,
        journal_suffix=_JOURNAL_SUFFIX,
        lock_suffix=_LOCK_SUFFIX,
        unsupported_exc=UnsupportedRar5,
        platform_err="RAR5 reclamation supports Windows and Linux only",
        dir_err="Existing non-redirected output directory required",
        prepare_fn=_prepare,
        verify_all_fn=_verify_all,
        decode_member_fn=lambda _src, m, out, cancel: _decode(resolved_decoder, archive_resolved, m, out, cancel),
        member_extent_fn=lambda m: (m.offset, m.packed_size, m.unpacked_size),
        stage_manifest_fn=lambda path, state: stage_manifest(path, state),
        keep_source_ro_during_decode=True,
        insufficient_space_msg_fn=lambda _r: "Insufficient space for RAR5 reclaim",
        next_space_msg="Insufficient space for the next RAR5 member",
        block_label="member",
        cancel_event=cancel_event,
        progress_cb=progress_cb,
        saved_cb=saved_cb,
        puncher=puncher,
        min_headroom=min_headroom,
        inspect_only=inspect_only,
    )


def inspect_reclaim(archive_path, output_dir, **kwargs):
    """Verify archive and return a read-only budget report."""
    return _run(archive_path, output_dir, inspect_only=True, **kwargs)


def extract_reclaim(archive_path, output_dir, **kwargs):
    """Destructively reclaim supported members; explicit consent is required."""
    archive = Path(archive_path).absolute()
    _check_file(archive)
    archive = archive.resolve()
    with _operation_lock(archive):
        return _run(archive, output_dir, **kwargs)
