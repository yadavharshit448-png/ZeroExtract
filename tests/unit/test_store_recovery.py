"""Exercise real file writes, sparse IO, checkpoints, fault boundaries, and restarted processes."""
from __future__ import annotations

import errno
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

import pytest

from tests.fixtures.archive_builder import create_multi_part_zip, create_simple_zip
from tests.fixtures.harness import get_allocated_file_size
from zeroextract.formats import rar_store as store
from zeroextract.formats.multi_volume import MultiVolumeStreamer
from zeroextract.formats.rar_sparse import RAR5_SIGNATURE, RarSparseExtractor
from zeroextract.formats.sevenz_sparse import SEVENZ_SIGNATURE, SevenZSparseExtractor
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.preverify import run_preflight


def header(kind: int, flags: int, body: bytes) -> bytes:
    raw = struct.pack("<BHH", kind, flags, len(body) + 7) + body
    return struct.pack("<H", zlib.crc32(raw) & 0xFFFF) + raw


def make_set(
    root: Path,
    payload: bytes,
    parts: int = 2,
    *,
    stem: str = "demo",
    member_name: str = "data.bin",
) -> list[Path]:
    volumes: list[Path] = []
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    name_bytes = member_name.encode("ascii")
    for i in range(parts):
        data = payload[len(payload) * i // parts : len(payload) * (i + 1) // parts]
        flags = 0x8000 | int(i > 0) | (2 if i < parts - 1 else 0)
        body = (
            struct.pack(
                "<IIBIIBBHI",
                len(data),
                len(payload),
                2,
                crc if i == parts - 1 else (zlib.crc32(data) & 0xFFFFFFFF),
                0,
                20,
                0x30,
                len(name_bytes),
                0x20,
            )
            + name_bytes
        )
        path = root / f"{stem}.part{i + 1:02}.rar"
        path.write_bytes(
            store.SIGNATURE
            + header(0x73, 1, bytes(6))
            + header(0x74, flags, body)
            + data
            + header(0x7B, int(i < parts - 1), b"")
        )
        volumes.append(path)
    return volumes


def make_two_member_sparse_set(root: Path, stem: str = "twomem") -> tuple[list[Path], bytes, bytes, tuple[int, int]]:
    """Build a 2-member, 2-volume RAR4 Store archive with a mid-volume header interval.

    Volume 1 layout:
    - [0 .. 65536): RAR4 signature + main header + member1 header + start of member1 payload
    - [65536 .. 131072): member1 payload (eligible for punching)
    - [131072 .. 196608): member1 tail + member2 0x74 header + start of member2 payload (protected!)
    - [196608 .. 393216): member2 payload batch 1 (eligible for punching)
    - [393216 .. ~680000): member2 payload batch 2 in vol 1 + end marker
    Volume 2 contains the rest of member2 payload.
    """
    member1 = os.urandom(150_000)
    member2_v1 = os.urandom(520_000)
    member2_v2 = os.urandom(140_000)
    member2 = member2_v1 + member2_v2

    def _file_hdr(name: str, slice_len: int, full_len: int, flags: int, crc: int) -> bytes:
        nb = name.encode("ascii")
        body = (
            struct.pack("<IIBIIBBHI", slice_len, full_len, 2, crc, 0, 20, 0x30, len(nb), 0x20)
            + nb
        )
        return header(0x74, flags, body)

    prefix = store.SIGNATURE + header(0x73, 1, bytes(6))
    m1_hdr = _file_hdr("alpha.bin", len(member1), len(member1), 0x8000, zlib.crc32(member1) & 0xFFFFFFFF)
    m2_v1_hdr = _file_hdr(
        "beta.bin",
        len(member2_v1),
        len(member2),
        0x8000 | 0x0002,
        zlib.crc32(member2_v1) & 0xFFFFFFFF,
    )
    m2_v1_hdr_offset = len(prefix) + len(m1_hdr) + len(member1)
    assert 131072 <= m2_v1_hdr_offset and m2_v1_hdr_offset + len(m2_v1_hdr) <= 196608

    vol1 = root / f"{stem}.part01.rar"
    vol1.write_bytes(
        prefix + m1_hdr + member1 + m2_v1_hdr + member2_v1 + header(0x7B, 1, b"")
    )

    m2_v2_hdr = _file_hdr(
        "beta.bin",
        len(member2_v2),
        len(member2),
        0x8000 | 0x0001,
        zlib.crc32(member2) & 0xFFFFFFFF,
    )
    vol2 = root / f"{stem}.part02.rar"
    vol2.write_bytes(prefix + m2_v2_hdr + member2_v2 + header(0x7B, 0, b""))
    return [vol1, vol2], member1, member2, (m2_v1_hdr_offset, m2_v1_hdr_offset + len(m2_v1_hdr))


def restart(archive: Path | list[Path], output: Path) -> None:
    targets = [str(a) for a in archive] if isinstance(archive, list) else [str(archive)]
    subprocess.run(
        [sys.executable, "-m", "zeroextract", *targets, "-o", str(output), "--min-headroom", "0"],
        check=True,
    )


def _sha256_map(paths: list[Path]) -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def _assert_sha256_unchanged(before: dict[Path, str]) -> None:
    for p, digest in before.items():
        assert p.exists(), f"Rejected input path was deleted/missing: {p}"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == digest, (
            f"Source bytes modified on rejection for {p}"
        )


def _assert_bytes_match_hashes(actual: bytes, expected: bytes) -> None:
    assert actual == expected
    assert hashlib.md5(actual).digest() == hashlib.md5(expected).digest()
    assert (zlib.crc32(actual) & 0xFFFFFFFF) == (zlib.crc32(expected) & 0xFFFFFFFF)


def _query_fsutil_ranges(path: Path) -> list[tuple[int, int]]:
    res = subprocess.run(
        ["fsutil", "sparse", "queryrange", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    ranges: list[tuple[int, int]] = []
    for m in re.finditer(r"Offset:\s*0x([0-9a-fA-F]+)\s+Length:\s*0x([0-9a-fA-F]+)", res.stdout):
        ranges.append((int(m.group(1), 16), int(m.group(2), 16)))
    return ranges


def _probe_windows_bounded_mount() -> tuple[Path | None, str]:
    """Probe whether an unprivileged size-limited Windows volume or quota exists."""
    env_root = os.environ.get("ZEROEXTRACT_QUOTA_ROOT")
    if env_root:
        candidate = Path(env_root)
        if candidate.exists():
            return candidate, ""
        return None, f"ZEROEXTRACT_QUOTA_ROOT does not exist: {env_root}"

    # Check if any mounted writable drive is already <= 512 MiB
    import ctypes
    drives_mask = ctypes.windll.kernel32.GetLogicalDrives()
    for idx in range(26):
        if not (drives_mask & (1 << idx)):
            continue
        drive_root = Path(f"{chr(ord('A') + idx)}:\\")
        try:
            usage = shutil.disk_usage(drive_root)
            if 0 < usage.total <= 512 * 1024**2 and os.access(drive_root, os.W_OK):
                return drive_root, ""
        except OSError:
            continue

    probe_drive = os.path.splitdrive(os.path.abspath("."))[0] or "C:"
    quota_res = subprocess.run(
        ["fsutil", "quota", "query", probe_drive],
        capture_output=True,
        text=True,
    )
    detail = (quota_res.stderr or quota_res.stdout).strip() or f"rc={quota_res.returncode}"
    return None, (
        f"Unprivileged bounded Windows mount/quota unavailable (fsutil quota query {probe_drive}: {detail}); "
        "set ZEROEXTRACT_QUOTA_ROOT to a <=512 MiB disposable volume to run Windows quota fill test"
    )


def test_disk_full_at_checkpoint_then_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = os.urandom(4 * 1024 * 1024)
    vols = make_set(tmp_path, payload)
    original = [v.read_bytes() for v in vols]
    dest = tmp_path / "output"
    journal = store.sidecar(vols[0])
    monkeypatch.setattr(store, "BATCH", 512 * 1024)
    commit = store.save_cursor

    def fail(f, count):
        if count == 2:
            raise OSError(errno.ENOSPC, "injected at checkpoint")
        commit(f, count)

    monkeypatch.setattr(store, "save_cursor", fail)
    with pytest.raises(OSError, match="checkpoint"):
        store.run_store(vols, dest, journal)

    now = vols[0].read_bytes()
    assert now[:65536] == original[0][:65536]
    if SparsePuncher().is_sparse_supported(vols[0]):
        assert now[65536 : 512 * 1024] == bytes(512 * 1024 - 65536)
    assert now[512 * 1024 :] == original[0][512 * 1024 :]
    assert vols[1].read_bytes() == original[1]
    if sys.platform == "win32" and SparsePuncher().is_sparse_supported(vols[0]):
        ranges = _query_fsutil_ranges(vols[0])
        assert ranges and ranges[0] == (0, 65536)

    restart(vols[1], dest)
    _assert_bytes_match_hashes((dest / "data.bin").read_bytes(), payload)
    assert not any(v.exists() for v in vols)
    assert not journal.exists()
    assert not store.cursor_path(journal).exists()


def test_corrupt_or_incomplete_volume_preserved(tmp_path: Path) -> None:
    volumes = make_set(tmp_path, os.urandom(1024 * 1024))
    volumes[1].write_bytes(volumes[1].read_bytes()[:-7])
    before = _sha256_map(volumes)
    with pytest.raises(store.CorruptionError):
        store.run_store(volumes, tmp_path / "out", store.sidecar(volumes[0]))
    _assert_sha256_unchanged(before)


def test_restart_after_first_unlink(tmp_path: Path) -> None:
    data = os.urandom(512 * 1024)
    volumes = make_set(tmp_path, data)
    dest = tmp_path / "out"

    def stop(path, index):
        raise InterruptedError()

    with pytest.raises(InterruptedError):
        store.run_store(volumes, dest, store.sidecar(volumes[0]), volume_done=stop)
    assert not volumes[0].exists()
    assert volumes[1].exists()
    restart(volumes[0], dest)
    _assert_bytes_match_hashes((dest / "data.bin").read_bytes(), data)
    assert not volumes[1].exists()


def test_real_quota(tmp_path: Path) -> None:
    if sys.platform == "win32":
        root, skip_reason = _probe_windows_bounded_mount()
        if root is None:
            pytest.skip(skip_reason)
    else:
        env_root = os.environ.get("ZEROEXTRACT_QUOTA_ROOT")
        if not env_root:
            pytest.skip("requires disposable bounded filesystem via ZEROEXTRACT_QUOTA_ROOT")
        root = Path(env_root)

    assert shutil.disk_usage(root).total <= 512 * 1024**2
    with tempfile.TemporaryDirectory(dir=root) as directory:
        work = Path(directory)
        payload = os.urandom(128 * 1024**2)
        vols = make_set(work, payload, parts=4)
        total_archive_size = sum(v.stat().st_size for v in vols)
        assert all(v.stat().st_size > total_archive_size * 0.15 for v in vols)

        filler = work / "filler"
        keep_free = len(payload) * 15 // 100
        fill_bytes = shutil.disk_usage(work).free - keep_free
        if fill_bytes > 0:
            with filler.open("wb") as f:
                if hasattr(os, "posix_fallocate"):
                    os.posix_fallocate(f.fileno(), 0, fill_bytes)
                else:
                    zero_blk = b"\x00" * (1024 * 1024)
                    remaining = fill_bytes
                    while remaining > 0:
                        chunk = zero_blk[: min(len(zero_blk), remaining)]
                        f.write(chunk)
                        remaining -= len(chunk)
                    f.flush()
                    os.fsync(f.fileno())
        restart(vols[0], work / "out")
        _assert_bytes_match_hashes((work / "out" / "data.bin").read_bytes(), payload)
        assert not any(v.exists() for v in vols)


def test_incompressible_multipart_store_volumes_over_15pct_and_ntfs_sparse_reduction(
    tmp_path: Path,
) -> None:
    """Incompressible 4-part Store (each volume 25% > 15% of archive) shrinks via NTFS sparse + unlink."""
    payload = os.urandom(8 * 1024 * 1024)
    vols = make_set(tmp_path, payload, parts=4, stem="bigpack")
    total_archive_size = sum(v.stat().st_size for v in vols)
    for v in vols:
        assert v.stat().st_size > total_archive_size * 0.15

    dest = tmp_path / "out"
    journal = store.sidecar(vols[0])
    state = store.plan(vols, dest, journal, batch_size=512 * 1024)
    est = store.headroom(state, vols, dest, cushion=0, journal_path=journal)
    if SparsePuncher().is_sparse_supported(vols[0]):
        # Peak required budget stays strictly under 15% of archive size even though each volume is 25%
        assert int(est) < total_archive_size * 15 // 100

    punch_allocs: list[tuple[str, int, int, list[tuple[int, int]]]] = []
    orig_punch = SparsePuncher.punch_hole

    def spy_punch(self, file_path_or_handle, offset: int, length: int, cluster_size: int = 65536) -> int:
        p = Path(file_path_or_handle)
        before_alloc = get_allocated_file_size(p)
        freed = orig_punch(self, file_path_or_handle, offset, length, cluster_size=cluster_size)
        after_alloc = get_allocated_file_size(p)
        fsutil_ranges = _query_fsutil_ranges(p) if sys.platform == "win32" else []
        punch_allocs.append((p.name, before_alloc, after_alloc, fsutil_ranges))
        return freed

    saved_bytes: list[int] = []
    unlinked_order: list[str] = []

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(SparsePuncher, "punch_hole", spy_punch)
        count = store.run_store(
            vols,
            dest,
            journal,
            batch_size=512 * 1024,
            saved=saved_bytes.append,
            volume_done=lambda p, _idx: unlinked_order.append(Path(p).name),
        )

    assert count == 1
    _assert_bytes_match_hashes((dest / "data.bin").read_bytes(), payload)
    assert not any(v.exists() for v in vols)
    assert unlinked_order == [v.name for v in vols]

    if SparsePuncher().is_sparse_supported(tmp_path):
        assert len(punch_allocs) >= 4
        assert sum(saved_bytes) > 0
        assert any(after < before for _, before, after, _ in punch_allocs)
        if sys.platform == "win32":
            # Verify FSCTL_SET_ZERO_DATA produced real unallocated holes visible to fsutil
            assert any(len(ranges) >= 2 for _, _, _, ranges in punch_allocs)


@pytest.mark.parametrize(
    "boundary",
    [
        "write",
        "output_fsync",
        "cursor_save",
        "manifest_unlink_intent",
        "punch_hole",
        "durable_replace",
        "volume_unlink",
    ],
)
def test_fault_injection_matrix_preserves_uncommitted_bytes_and_recovers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    """Inject faults at every persistence/reclamation boundary and verify safe recovery."""
    payload = os.urandom(3 * 1024 * 1024)
    vols = make_set(tmp_path, payload, parts=3, stem=f"fault_{boundary}")
    originals = [v.read_bytes() for v in vols]
    dest = tmp_path / "out"
    journal = store.sidecar(vols[0])
    temp_staging = store.staging(dest / "data.bin")

    output_fds: set[int] = set()
    real_path_open = Path.open

    class _TrackedFile:
        def __init__(self, inner, fail_on_second_write: bool) -> None:
            self._inner = inner
            self._fail_write = fail_on_second_write
            self._writes = 0

        def fileno(self) -> int:
            return self._inner.fileno()

        def write(self, data):
            self._writes += 1
            if self._fail_write and self._writes == 2:
                raise OSError(errno.ENOSPC, f"injected failure at {boundary}")
            return self._inner.write(data)

        def __getattr__(self, item):
            return getattr(self._inner, item)

        def __enter__(self):
            self._inner.__enter__()
            output_fds.add(self._inner.fileno())
            return self

        def __exit__(self, *args):
            output_fds.discard(self._inner.fileno())
            return self._inner.__exit__(*args)

    if boundary == "write":
        def wrapped_open(self: Path, mode: str = "r", *args, **kwargs):
            fh = real_path_open(self, mode, *args, **kwargs)
            if self == temp_staging and ("r+" in mode or "x+" in mode):
                return _TrackedFile(fh, fail_on_second_write=True)
            return fh

        monkeypatch.setattr(Path, "open", wrapped_open)

    elif boundary == "output_fsync":
        def wrapped_open_fsync(self: Path, mode: str = "r", *args, **kwargs):
            fh = real_path_open(self, mode, *args, **kwargs)
            if self == temp_staging and ("r+" in mode or "x+" in mode):
                return _TrackedFile(fh, fail_on_second_write=False)
            return fh

        monkeypatch.setattr(Path, "open", wrapped_open_fsync)
        real_fsync = store.sync_file
        fsync_hits = 0

        def failing_fsync(fd: int) -> None:
            nonlocal fsync_hits
            if fd in output_fds:
                fsync_hits += 1
                if fsync_hits == 2:
                    raise OSError(errno.EIO, "injected failure at output os.fsync")
            real_fsync(fd)

        monkeypatch.setattr(store, "sync_file", failing_fsync)

    elif boundary == "cursor_save":
        real_save_cursor = store.save_cursor

        def failing_cursor(file, count: int) -> None:
            if count == 2:
                raise OSError(errno.ENOSPC, "injected failure at cursor_save")
            real_save_cursor(file, count)

        monkeypatch.setattr(store, "save_cursor", failing_cursor)

    elif boundary == "manifest_unlink_intent":
        real_stage_manifest = store.stage_manifest
        stage_calls = 0

        def failing_stage(j: Path, s: dict) -> None:
            nonlocal stage_calls
            stage_calls += 1
            if stage_calls == 2 and s.get("unlink_intent"):
                raise OSError(errno.ENOSPC, "injected failure at manifest_unlink_intent")
            real_stage_manifest(j, s)

        monkeypatch.setattr(store, "stage_manifest", failing_stage)

    elif boundary == "punch_hole":
        real_punch = SparsePuncher.punch_hole
        punch_calls = 0

        def failing_punch(self, handle, offset: int, length: int, cluster_size: int = 65536) -> int:
            nonlocal punch_calls
            punch_calls += 1
            if punch_calls == 2:
                raise OSError(errno.EIO, "injected failure at punch_hole")
            return real_punch(self, handle, offset, length, cluster_size=cluster_size)

        monkeypatch.setattr(SparsePuncher, "punch_hole", failing_punch)

    elif boundary == "durable_replace":
        real_replace = store.durable_replace

        def failing_replace(src: Path, dst: Path) -> None:
            if dst == dest / "data.bin":
                raise OSError(errno.EACCES, "injected failure at durable_replace")
            real_replace(src, dst)

        monkeypatch.setattr(store, "durable_replace", failing_replace)

    elif boundary == "volume_unlink":
        real_unlink = Path.unlink

        def failing_unlink(self: Path, missing_ok: bool = False) -> None:
            if self == vols[0]:
                raise PermissionError(errno.EACCES, "injected failure at volume_unlink")
            real_unlink(self, missing_ok=missing_ok)

        monkeypatch.setattr(Path, "unlink", failing_unlink)

    with pytest.raises(OSError, match="injected failure"):
        store.run_store(vols, dest, journal, batch_size=512 * 1024)

    # Check preservation of uncommitted source bytes before restart
    if boundary in ("write", "output_fsync", "cursor_save", "punch_hole"):
        # Batch 2 (at offset 512 KiB in vol 0) must remain completely intact!
        assert vols[0].exists()
        assert vols[0].read_bytes()[512 * 1024 :] == originals[0][512 * 1024 :]
        assert vols[1].read_bytes() == originals[1]
        assert vols[2].read_bytes() == originals[2]
    elif boundary == "manifest_unlink_intent":
        # Volume 0 must NOT be unlinked when intent failed to stage
        assert vols[0].exists()
        assert vols[1].read_bytes() == originals[1]
        assert vols[2].read_bytes() == originals[2]
    elif boundary == "volume_unlink":
        # Intent was journaled, volume 0 failed unlink; remaining volumes intact
        manifest_state = store.load_manifest(journal)
        assert 0 in manifest_state.get("unlink_intent", [])
        assert vols[0].exists()
        assert vols[1].read_bytes() == originals[1]
        assert vols[2].read_bytes() == originals[2]
    elif boundary == "durable_replace":
        # Volumes were already consumed and data.bin.unpack_part is staged for publish
        assert temp_staging.exists()

    # Restore clean hooks and resume from fresh state/process
    monkeypatch.undo()
    resume_target = vols[1] if not vols[0].exists() else vols[0]
    restart(resume_target, dest)
    _assert_bytes_match_hashes((dest / "data.bin").read_bytes(), payload)
    assert not any(v.exists() for v in vols)
    assert not journal.exists()
    assert not store.cursor_path(journal).exists()


@pytest.mark.parametrize("kill_side", ["before_cursor", "after_cursor_before_punch", "after_part01_unlink"])
def test_subprocess_kill_across_checkpoint_and_restart_with_multiple_remaining_parts(
    tmp_path: Path,
    kill_side: str,
) -> None:
    """Kill a real OS subprocess across checkpoint/unlink boundaries and restart with remaining parts."""
    import time

    payload = os.urandom(3 * 1024 * 1024)
    vols = make_set(tmp_path, payload, parts=3, stem=f"kill_{kill_side}")
    originals = [v.read_bytes() for v in vols]
    dest = tmp_path / "out"
    journal = store.sidecar(vols[0])
    ready_flag = tmp_path / "boundary_ready.flag"

    # Small deterministic child driver running real zeroextract.cli.main.main
    driver = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from zeroextract.formats import rar_store\n"
        "from zeroextract.cli.main import main\n"
        f"mode = {kill_side!r}\n"
        f"flag = Path({str(ready_flag)!r})\n"
        "orig_save = rar_store.save_cursor\n"
        "orig_unlink = Path.unlink\n"
        "def wait_forever(tag):\n"
        "    flag.write_text(tag, encoding='utf-8')\n"
        "    time.sleep(15)\n"
        "def hook_save(f, count):\n"
        "    if mode == 'before_cursor' and count == 2:\n"
        "        wait_forever('BOUNDARY_READY')\n"
        "    orig_save(f, count)\n"
        "    if mode == 'after_cursor_before_punch' and count == 2:\n"
        "        wait_forever('BOUNDARY_READY')\n"
        "def hook_unlink(self, missing_ok=False):\n"
        "    orig_unlink(self, missing_ok=missing_ok)\n"
        "    if mode == 'after_part01_unlink' and self.name.endswith('.part01.rar'):\n"
        "        wait_forever('BOUNDARY_READY')\n"
        "rar_store.save_cursor = hook_save\n"
        "Path.unlink = hook_unlink\n"
        f"sys.exit(main([{str(vols[0])!r}, '-o', {str(dest)!r}, '--chunk-size', str(512*1024), '--min-headroom', '0', '-q']))\n"
    )

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    repo_root = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = f"{repo_root}{os.pathsep}{env.get('PYTHONPATH', '')}".rstrip(os.pathsep)

    proc = subprocess.Popen(
        [sys.executable, "-c", driver],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if ready_flag.exists():
                break
            if proc.poll() is not None:
                break
            time.sleep(0.02)
        if not ready_flag.exists():
            if proc.poll() is None:
                proc.kill()
            out_s, err_s = proc.communicate(timeout=5)
            pytest.fail(f"Child failed to reach boundary (rc={proc.returncode}): out={out_s!r} err={err_s!r}")
        proc.kill()
        proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    assert journal.exists()
    if kill_side in ("before_cursor", "after_cursor_before_punch"):
        assert vols[0].exists()
        assert vols[0].read_bytes()[512 * 1024 :] == originals[0][512 * 1024 :]
        assert vols[1].read_bytes() == originals[1]
        assert vols[2].read_bytes() == originals[2]
        # Pass remaining parts (or all parts) in a fresh process
        restart([vols[0], vols[1], vols[2]], dest)
    else:
        assert not vols[0].exists()
        assert vols[1].exists() and vols[2].exists()
        assert vols[1].read_bytes() == originals[1]
        assert vols[2].read_bytes() == originals[2]
        # Restart passing multiple remaining parts AFTER part01 deletion
        restart([vols[1], vols[2]], dest)

    _assert_bytes_match_hashes((dest / "data.bin").read_bytes(), payload)
    assert not any(v.exists() for v in vols)
    assert not journal.exists()
    assert not store.cursor_path(journal).exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows NTFS FSCTL_SET_ZERO_DATA and fsutil")
def test_real_sparse_io_handle_sharing_and_protected_intervals_ntfs(tmp_path: Path) -> None:
    """Exercise production handle-sharing + FSCTL_SET_ZERO_DATA + fsutil queryrange on NTFS."""
    puncher = SparsePuncher()
    if not puncher.is_sparse_supported(tmp_path):
        pytest.skip("Volume does not support NTFS sparse files")

    vols, member1, member2, (hdr_start, hdr_end) = make_two_member_sparse_set(tmp_path)
    orig_vol1 = vols[0].read_bytes()
    dest = tmp_path / "out"
    journal = store.sidecar(vols[0])

    # Hold an active production read handle open across FSCTL_SET_ZERO_DATA calls, and pause
    # after beta.bin's first batch inside vol 1 (before vol 1 is finished/unlinked).
    cancel_ev = None
    import threading
    cancel_ev = threading.Event()
    punch_events = 0

    def on_saved(delta: int) -> None:
        nonlocal punch_events
        punch_events += 1
        if punch_events >= 2:
            cancel_ev.set()

    with vols[0].open("rb") as shared_reader:
        with pytest.raises(InterruptedError):
            store.run_store(
                vols,
                dest,
                journal,
                batch_size=256 * 1024,
                saved=on_saved,
                cancel=cancel_ev,
            )
        # Verify shared reader still sees byte-identical protected first-64 KiB and later header interval
        shared_reader.seek(0)
        head_64k = shared_reader.read(65536)
        assert head_64k == orig_vol1[:65536]
        shared_reader.seek(131072)
        later_interval = shared_reader.read(196608 - 131072)
        assert later_interval == orig_vol1[131072:196608]

    assert vols[0].exists()
    assert get_allocated_file_size(vols[0]) < vols[0].stat().st_size

    ranges = _query_fsutil_ranges(vols[0])
    # First 64 KiB [0, 65536) and later header interval [131072, 196608) must remain allocated
    assert any(off <= 0 and off + length >= 65536 for off, length in ranges), f"First 64 KiB not allocated: {ranges}"
    assert any(off <= 131072 and off + length >= 196608 for off, length in ranges), (
        f"Later header interval [131072, 196608) not preserved: {ranges}"
    )
    # Punched holes [65536, 131072) and [196608, 393216) must not be allocated
    for off, length in ranges:
        assert not (off < 131072 and off + length > 65536), f"Unexpected allocation in first hole: {(off, length)}"
        assert not (off < 393216 and off + length > 196608), f"Unexpected allocation in second hole: {(off, length)}"

    now = vols[0].read_bytes()
    assert now[:65536] == orig_vol1[:65536]
    assert now[131072:196608] == orig_vol1[131072:196608]
    assert now[hdr_start:hdr_end] == orig_vol1[hdr_start:hdr_end]

    # Resume and verify final outputs
    restart(vols[0], dest)
    _assert_bytes_match_hashes((dest / "alpha.bin").read_bytes(), member1)
    _assert_bytes_match_hashes((dest / "beta.bin").read_bytes(), member2)
    assert not any(v.exists() for v in vols)


def test_rejected_missing_volume_preserves_sha256(tmp_path: Path) -> None:
    vols = make_set(tmp_path, os.urandom(768 * 1024), parts=3, stem="missing")
    vols[1].unlink()
    remaining = [vols[0], vols[2]]
    before = _sha256_map(remaining)

    report = run_preflight(vols[0], output_dir=tmp_path / "out_rar", min_headroom=0)
    assert report.ok is False
    with pytest.raises((FileNotFoundError, store.CorruptionError)):
        store.run_store([vols[0], vols[1], vols[2]], tmp_path / "out_rar", store.sidecar(vols[0]))
    _assert_sha256_unchanged(before)

    zvols = create_multi_part_zip(
        tmp_path / "zmissing.zip",
        {"a.bin": os.urandom(40_000), "b.bin": os.urandom(40_000)},
        max_volume_size=24_000,
        compression=zipfile.ZIP_STORED,
    )
    assert len(zvols) >= 3
    zvols[1].unlink()
    z_rem = [p for p in zvols if p.exists()]
    z_before = _sha256_map(z_rem)
    z_report = run_preflight(zvols[0], output_dir=tmp_path / "out_zip", min_headroom=0)
    assert z_report.ok is False
    _assert_sha256_unchanged(z_before)


def test_rejected_malformed_and_broken_split_chain_preserve_sha256(tmp_path: Path) -> None:
    # 1. Malformed RAR4 header CRC
    bad_crc_dir = tmp_path / "bad_crc"
    bad_crc_dir.mkdir()
    vols_bad = make_set(bad_crc_dir, os.urandom(256 * 1024), parts=2, stem="badcrc")
    raw = bytearray(vols_bad[0].read_bytes())
    raw[9] ^= 0xFF
    vols_bad[0].write_bytes(raw)
    before_bad = _sha256_map(vols_bad)
    assert run_preflight(vols_bad[0], output_dir=bad_crc_dir / "out", min_headroom=0).ok is False
    with pytest.raises(store.CorruptionError):
        store.run_store(vols_bad, bad_crc_dir / "out", store.sidecar(vols_bad[0]))
    _assert_sha256_unchanged(before_bad)

    # 2. Broken split chain (part01 splits alpha.bin, part02 continues beta.bin)
    chain_dir = tmp_path / "broken_chain"
    chain_dir.mkdir()
    p1_data = os.urandom(128 * 1024)
    p2_data = os.urandom(128 * 1024)
    v1 = chain_dir / "chain.part01.rar"
    v2 = chain_dir / "chain.part02.rar"
    b1 = struct.pack("<IIBIIBBHI", len(p1_data), len(p1_data) + len(p2_data), 2, zlib.crc32(p1_data) & 0xFFFFFFFF, 0, 20, 0x30, 9, 0x20) + b"alpha.bin"
    b2 = struct.pack("<IIBIIBBHI", len(p2_data), len(p1_data) + len(p2_data), 2, zlib.crc32(p2_data) & 0xFFFFFFFF, 0, 20, 0x30, 8, 0x20) + b"beta.bin"
    v1.write_bytes(store.SIGNATURE + header(0x73, 1, bytes(6)) + header(0x74, 0x8002, b1) + p1_data + header(0x7B, 1, b""))
    v2.write_bytes(store.SIGNATURE + header(0x73, 1, bytes(6)) + header(0x74, 0x8001, b2) + p2_data + header(0x7B, 0, b""))
    before_chain = _sha256_map([v1, v2])
    assert run_preflight(v1, output_dir=chain_dir / "out", min_headroom=0).ok is False
    with pytest.raises(store.CorruptionError, match="Broken split chain"):
        store.run_store([v1, v2], chain_dir / "out", store.sidecar(v1))
    _assert_sha256_unchanged(before_chain)


def test_rejected_modified_partial_output_on_resume_preserves_sha256(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = os.urandom(2 * 1024 * 1024)
    vols = make_set(tmp_path, payload, parts=2, stem="modresume")
    dest = tmp_path / "out"
    journal = store.sidecar(vols[0])
    monkeypatch.setattr(store, "BATCH", 512 * 1024)

    real_save = store.save_cursor

    def stop_at_two(f, count: int) -> None:
        if count == 2:
            raise InterruptedError("stop at batch 2")
        real_save(f, count)

    monkeypatch.setattr(store, "save_cursor", stop_at_two)
    with pytest.raises(InterruptedError):
        store.run_store(vols, dest, journal)
    monkeypatch.undo()

    # Tamper with committed partial output file
    staging_file = store.staging(dest / "data.bin")
    assert staging_file.exists()
    tampered = bytearray(staging_file.read_bytes())
    tampered[0] ^= 0x55
    staging_file.write_bytes(tampered)

    before_vols = _sha256_map(vols)
    report = run_preflight(vols[0], output_dir=dest, min_headroom=0)
    assert report.ok is False
    with pytest.raises(store.CorruptionError, match="Output differs from checkpoint"):
        store.run_store(vols, dest, journal)
    _assert_sha256_unchanged(before_vols)


def _vint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _make_rar5_compressed_stub(path: Path, name: str, unpacked_size: int, packed_size: int = 64) -> None:
    nb = name.encode("utf-8")
    body = (
        _vint(2)  # hdr_type = file
        + _vint(0x02)  # hdr_flags = has data_size
        + _vint(packed_size)
        + _vint(0)  # file_flags
        + _vint(unpacked_size)
        + _vint(0x20)  # attrs
        + _vint(0x80)  # comp_info (method != 0)
        + _vint(0)  # host_os
        + _vint(len(nb))
        + nb
    )
    sz = _vint(len(body))
    crc = struct.pack("<I", zlib.crc32(sz + body) & 0xFFFFFFFF)
    path.write_bytes(RAR5_SIGNATURE + crc + sz + body + (b"\x00" * packed_size))


def test_rejected_insufficient_space_compressed_rar_7z_zip_preserves_sha256(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Compressed RAR (external_rar)
    rar_p = tmp_path / "comp.rar"
    _make_rar5_compressed_stub(rar_p, "big_game.pak", unpacked_size=50_000_000)
    rar_before = _sha256_map([rar_p])
    with monkeypatch.context() as mp:
        mp.setattr(RarSparseExtractor, "_find_unrar", lambda self: "unrar")
        mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 1_000_000)
        rep_rar = run_preflight(rar_p, output_dir=tmp_path / "out_rar", min_headroom=0)
        assert rep_rar.ok is False
        assert rep_rar.strategy == "external_rar"
        assert rep_rar.first_over_budget is not None
        assert rep_rar.first_over_budget.member_name == "big_game.pak"
    _assert_sha256_unchanged(rar_before)

    # 2. Compressed 7z (external_7z)
    sz_p = tmp_path / "comp.7z"
    sz_p.write_bytes(SEVENZ_SIGNATURE + b"\x00" * 32)
    sz_before = _sha256_map([sz_p])
    slt_7z = "----------\nPath = big_game.pak\nSize = 50000000\nPacked Size = 1000\nAttributes = A\n"
    with monkeypatch.context() as mp:
        mp.setattr(SevenZSparseExtractor, "_find_7z", lambda self: "7z")
        mp.setattr(
            "zeroextract.formats.sevenz_sparse.subprocess.run",
            lambda *a, **k: type("R", (), {"returncode": 0, "stdout": slt_7z, "stderr": ""})(),
        )
        mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 1_000_000)
        rep_7z = run_preflight(sz_p, output_dir=tmp_path / "out_7z", min_headroom=0)
        assert rep_7z.ok is False
        assert rep_7z.strategy == "external_7z"
        assert rep_7z.first_over_budget is not None
        assert rep_7z.first_over_budget.member_name == "big_game.pak"
    _assert_sha256_unchanged(sz_before)

    # 3. Compressed single ZIP (zip_reverse)
    zip_p = tmp_path / "comp.zip"
    create_simple_zip(zip_p, {"zero_heavy.bin": b"\x00" * (4 * 1024 * 1024)}, compression=zipfile.ZIP_DEFLATED)
    zip_before = _sha256_map([zip_p])
    with monkeypatch.context() as mp:
        mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 500_000)
        rep_zip = run_preflight(zip_p, output_dir=tmp_path / "out_zip", min_headroom=0)
        assert rep_zip.ok is False
        assert rep_zip.strategy == "zip_reverse"
        assert rep_zip.first_over_budget is not None
        assert rep_zip.first_over_budget.shortage_bytes > 0
    _assert_sha256_unchanged(zip_before)

    # 4. Compressed multipart ZIP (multipart_zip)
    mzip_vols = create_multi_part_zip(
        tmp_path / "mcomp.zip",
        {
            "big_a.bin": os.urandom(16 * 1024) + (b"\x00" * (2 * 1024 * 1024)),
            "big_b.bin": os.urandom(16 * 1024) + (b"\x00" * (2 * 1024 * 1024)),
        },
        max_volume_size=8 * 1024,
        compression=zipfile.ZIP_DEFLATED,
    )
    assert len(mzip_vols) >= 3
    mzip_before = _sha256_map(mzip_vols)
    with monkeypatch.context() as mp:
        mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 500_000)
        rep_mzip = run_preflight(mzip_vols[0], output_dir=tmp_path / "out_mzip", min_headroom=0)
        assert rep_mzip.ok is False
        assert rep_mzip.strategy == "multipart_zip"
        assert rep_mzip.first_over_budget is not None
        assert rep_mzip.first_over_budget.shortage_bytes > 0
    _assert_sha256_unchanged(mzip_before)


def test_manifest_key_fallback_without_localappdata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify manifest_key() resolves a safe fallback when LOCALAPPDATA / XDG_STATE_HOME are unset."""
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    key = store.manifest_key()
    assert len(key) == 32
    assert store.manifest_key() == key


def test_rejected_output_aliasing_source_or_journal_preserves_sha256(tmp_path: Path) -> None:
    # 1. RAR4 Store member aliases source volume
    r_dir = tmp_path / "rar_alias"
    r_dir.mkdir()
    vols = make_set(r_dir, os.urandom(64 * 1024), parts=2, stem="pack", member_name="pack.part01.rar")
    before_r = _sha256_map(vols)
    rep_r = run_preflight(vols[0], extract_here=True, min_headroom=0)
    assert rep_r.ok is False
    with pytest.raises(FileExistsError, match="Output collision"):
        store.run_store(vols, r_dir, store.sidecar(vols[0]))
    _assert_sha256_unchanged(before_r)

    # 2. RAR4 Store member aliases journal path
    rj_dir = tmp_path / "rar_j_alias"
    rj_dir.mkdir()
    j_name = store.sidecar(rj_dir / "pack.part01.rar").name
    jvols = make_set(rj_dir, os.urandom(64 * 1024), parts=2, stem="pack", member_name=j_name)
    before_rj = _sha256_map(jvols)
    assert run_preflight(jvols[0], extract_here=True, min_headroom=0).ok is False
    _assert_sha256_unchanged(before_rj)

    # 3. ZIP member aliases source ZIP on --extract-here
    z_dir = tmp_path / "zip_alias"
    z_dir.mkdir()
    zp = z_dir / "self.zip"
    create_simple_zip(zp, {"self.zip": b"aliasing payload"}, compression=zipfile.ZIP_STORED)
    before_z = _sha256_map([zp])
    rep_z = run_preflight(zp, extract_here=True, min_headroom=0)
    assert rep_z.ok is False
    _assert_sha256_unchanged(before_z)

    # 4. Output dir itself equals source file
    rep_dir_alias = run_preflight(zp, output_dir=zp, min_headroom=0)
    assert rep_dir_alias.ok is False
    _assert_sha256_unchanged(before_z)


def test_cross_drive_headroom_and_rejection_portable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate source and output on distinct filesystems (st_dev) portably across Windows & Linux."""
    src_dir = tmp_path / "src_vol"
    dst_dir = tmp_path / "dst_vol"
    src_dir.mkdir()
    dst_dir.mkdir()

    payload = os.urandom(2 * 1024 * 1024)
    vols = make_set(src_dir, payload, parts=4, stem="xdrive")
    before = _sha256_map(vols)
    journal = store.sidecar(vols[0])
    state = store.plan(vols, dst_dir, journal, batch_size=512 * 1024)

    orig_stat = Path.stat
    src_norm = os.path.normcase(os.path.realpath(src_dir))
    dst_norm = os.path.normcase(os.path.realpath(dst_dir))

    def _norm(p: Path | str) -> str:
        return os.path.normcase(os.path.abspath(os.fspath(p)))

    def fake_stat(self: Path, *args, **kwargs):
        st = orig_stat(self, *args, **kwargs)
        cand = _norm(self)
        if cand == dst_norm or cand.startswith(dst_norm + os.sep):
            fake_dev = 202
        elif cand == src_norm or cand.startswith(src_norm + os.sep):
            fake_dev = 101
        else:
            return st
        return os.stat_result((st[0], st[1], fake_dev, *st[3:]))

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(
        store,
        "_filesystem_label",
        lambda p: "DST_FS" if (_norm(p) == dst_norm or _norm(p).startswith(dst_norm + os.sep)) else "SRC_FS",
    )

    # Source FS (101) has huge free space, Destination FS (202) only has 1.5 MiB (< 2 MiB full output)
    est = store.headroom(
        state,
        vols,
        dst_dir,
        cushion=0,
        journal_path=journal,
        available_by_dev={101: 100 * 1024**3, 202: int(1.5 * 1024 * 1024)},
    )
    # Cross-drive extraction must NOT credit source volume punching/unlinking to destination peak
    assert est.peak_allocation == len(payload)
    assert est.first_over_budget is not None
    assert est.first_over_budget["filesystem"] == "DST_FS"

    # When destination FS is tight, run_store rejects and preserves exact source SHA-256
    monkeypatch.setattr(
        HeadroomMonitor,
        "get_free_space",
        lambda self, p: int(1.5 * 1024 * 1024) if (_norm(p) == dst_norm or _norm(p).startswith(dst_norm + os.sep)) else 100 * 1024**3,
    )
    with pytest.raises(OSError):
        store.run_store(vols, dst_dir, journal, batch_size=512 * 1024)
    _assert_sha256_unchanged(before)

    # With sufficient destination space, cross-drive extraction completes and cleans source volumes
    monkeypatch.setattr(
        HeadroomMonitor,
        "get_free_space",
        lambda self, p: 16 * 1024 * 1024,
    )
    assert store.run_store(vols, dst_dir, journal, batch_size=512 * 1024) == 1
    _assert_bytes_match_hashes((dst_dir / "data.bin").read_bytes(), payload)
    assert not any(v.exists() for v in vols)


@pytest.mark.skipif(sys.platform != "win32", reason="Real multi-drive Windows volume test")
def test_real_windows_cross_drive_extraction_and_budget_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise real Windows cross-drive source/output (distinct st_dev) when two drives are writable."""
    import ctypes

    src_dev = tmp_path.stat().st_dev
    other_root: Path | None = None
    candidates = [Path(tempfile.gettempdir()), Path.cwd()]
    drives_mask = ctypes.windll.kernel32.GetLogicalDrives()
    for idx in range(26):
        if drives_mask & (1 << idx):
            candidates.append(Path(f"{chr(ord('A') + idx)}:\\"))

    for cand in candidates:
        try:
            if cand.exists() and cand.stat().st_dev != src_dev:
                probe = tempfile.TemporaryDirectory(dir=cand)
                probe.cleanup()
                other_root = cand
                break
        except OSError:
            continue

    if other_root is None:
        pytest.skip("Only one writable filesystem drive available on this Windows host")

    with tempfile.TemporaryDirectory(dir=other_root) as other_dir:
        dst_root = Path(other_dir) / "extracted"
        payload = os.urandom(1024 * 1024)
        vols = make_set(tmp_path, payload, parts=2, stem="win_xdrive")
        before = _sha256_map(vols)

        # Reject when destination drive lacks space (via mocked headroom on destination)
        real_free = HeadroomMonitor.get_free_space
        monkeypatch.setattr(
            HeadroomMonitor,
            "get_free_space",
            lambda self, p: 100_000 if Path(p).stat().st_dev == other_root.stat().st_dev else real_free(self, p),
        )
        rep = run_preflight(vols[0], output_dir=dst_root, min_headroom=0)
        assert rep.ok is False
        assert rep.first_over_budget is not None
        _assert_sha256_unchanged(before)
        monkeypatch.undo()

        # Succeed across real distinct Windows drives
        rep_ok = run_preflight(vols[0], output_dir=dst_root, min_headroom=0)
        assert rep_ok.ok is True
        assert len(rep_ok.filesystem_budgets) >= 2
        restart(vols[0], dst_root)
        _assert_bytes_match_hashes((dst_root / "data.bin").read_bytes(), payload)
        assert not any(v.exists() for v in vols)


def _get_bounded_root() -> Path | None:
    if sys.platform == "win32":
        root, _ = _probe_windows_bounded_mount()
        return root
    env_root = os.environ.get("ZEROEXTRACT_QUOTA_ROOT")
    return Path(env_root) if env_root else None


def test_real_quota_compressed_zip_reclaims_and_handles_out_of_space(tmp_path: Path) -> None:
    """Bounded-filesystem compressed ZIP test: low-space extraction succeeds and real ENOSPC stops cleanly (T4)."""
    from zeroextract.cli.main import main
    from zeroextract.safety.journal import TransactionJournal

    root = _get_bounded_root()
    if root is None:
        pytest.skip("requires disposable bounded filesystem via ZEROEXTRACT_QUOTA_ROOT or Windows quota mount")

    assert shutil.disk_usage(root).total <= 512 * 1024**2
    with tempfile.TemporaryDirectory(dir=root) as directory:
        work = Path(directory)
        # Highly compressible multi-member ZIP (~40 MB total uncompressed, small compressed archive)
        part_data = {
            f"chunk_{i:02d}.bin": (f"ZIP_QUOTA_BLOCK_{i:02d}_".encode("ascii") * (400 * 1024 // 19))
            for i in range(6)
        }
        zp = work / "quota_comp.zip"
        create_simple_zip(zp, part_data, compression=zipfile.ZIP_DEFLATED)
        out_ok = work / "out_ok"

        assert main([str(zp), "-o", str(out_ok), "--min-headroom", "0", "-q"]) == 0
        assert zp.stat().st_size == 0
        for name, expected in part_data.items():
            _assert_bytes_match_hashes((out_ok / name).read_bytes(), expected)

        # Now fill the bounded volume almost completely so a real write hits ENOSPC
        zp_full = work / "quota_enospc.zip"
        large_members = {
            "a.bin": b"A" * (8 * 1024 * 1024),
            "b.bin": b"B" * (8 * 1024 * 1024),
        }
        create_simple_zip(zp_full, large_members, compression=zipfile.ZIP_DEFLATED)
        orig_full_sha = hashlib.sha256(zp_full.read_bytes()).hexdigest()

        filler = work / "filler_enospc"
        free_now = shutil.disk_usage(work).free
        # Leave ~2 MB free so preflight sees <16 MB -> refuses before any mutation
        fill_bytes = max(0, free_now - 2 * 1024 * 1024)
        if fill_bytes > 0:
            filler.write_bytes(b"\x00" * min(fill_bytes, 1024 * 1024))
            with filler.open("ab") as f_fill:
                rem = fill_bytes - min(fill_bytes, 1024 * 1024)
                blk = b"\x00" * (1024 * 1024)
                while rem > 0:
                    w = blk[: min(len(blk), rem)]
                    f_fill.write(w)
                    rem -= len(w)
                f_fill.flush()
                os.fsync(f_fill.fileno())

        out_enospc = work / "out_enospc"
        assert main([str(zp_full), "-o", str(out_enospc), "--min-headroom", "0", "-q"]) == 1
        assert hashlib.sha256(zp_full.read_bytes()).hexdigest() == orig_full_sha
        assert not TransactionJournal.sidecar_path_for(zp_full).exists()

        # Bypass preflight headroom via direct write into tiny remaining space to verify real OS ENOSPC cleanup
        out_real_fail = work / "out_real_fail"
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 100 * 1024 * 1024)
            rc = main([str(zp_full), "-o", str(out_real_fail), "--min-headroom", "0", "-q"])
            assert rc == 1
        assert not list(out_real_fail.rglob("*.unpack_part"))
        # Inspect remaining archive bytes, journal state, and committed output immediately before retry (T4)
        assert zp_full.exists() and zp_full.stat().st_size > 0
        fail_journal_p = TransactionJournal.sidecar_path_for(zp_full)
        assert fail_journal_p.exists()
        fail_journal = TransactionJournal.validate_existing_file(fail_journal_p)
        committed = fail_journal.get("completed_members", {})
        for rec in committed.values():
            fname = rec.get("filename")
            if fname:
                assert (out_real_fail / fname).exists()
                assert (out_real_fail / fname).stat().st_size == len(large_members[fname])
                assert (zlib.crc32((out_real_fail / fname).read_bytes()) & 0xFFFFFFFF) == rec["crc32"]
        filler.unlink()
        assert main([str(zp_full), "-o", str(out_real_fail), "--min-headroom", "0", "-q"]) == 0
        assert zp_full.stat().st_size == 0
        assert not fail_journal_p.exists()
        for name, expected in large_members.items():
            _assert_bytes_match_hashes((out_real_fail / name).read_bytes(), expected)


def test_compressed_zip_out_of_space_write_preserves_source_and_journal_and_resumes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Portable out-of-space compressed ZIP write failure preserves source & journal for clean resume (T4)."""
    import builtins
    import json
    from zeroextract.cli.main import main
    from zeroextract.safety.journal import TransactionJournal

    zp = tmp_path / "comp_enospc.zip"
    out_dir = tmp_path / "out_comp"
    members = {
        "first.bin": b"FIRST_COMPRESSED_" * 4096,
        "second.bin": b"SECOND_COMPRESSED_" * 4096,
    }
    create_simple_zip(zp, members, compression=zipfile.ZIP_DEFLATED)
    orig_sha = hashlib.sha256(zp.read_bytes()).hexdigest()

    # 1. Preflight refusal before mutation when free space is insufficient
    with monkeypatch.context() as mp:
        mp.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 1024)
        assert main([str(zp), "-o", str(out_dir), "--min-headroom", "0", "-q"]) == 1
    assert hashlib.sha256(zp.read_bytes()).hexdigest() == orig_sha
    assert not TransactionJournal.sidecar_path_for(zp).exists()
    assert not out_dir.exists()

    # 2. Mid-extraction ENOSPC on the second member (first member durably committed & truncated)
    real_open = builtins.open
    write_seen_files: set[str] = set()

    def enospc_on_second_member(file, mode="r", *args, **kwargs):
        fh = real_open(file, mode, *args, **kwargs)
        s = str(file)
        if "unpack_part" in s and "w" in mode:
            write_seen_files.add(Path(s).name)
            if len(write_seen_files) >= 2:
                def fail_write(_data):
                    raise OSError(28, "No space left on device")

                fh.write = fail_write  # type: ignore[method-assign]
        return fh

    with monkeypatch.context() as mp:
        mp.setattr(builtins, "open", enospc_on_second_member)
        assert main([str(zp), "-o", str(out_dir), "--min-headroom", "0", "-q"]) == 1

    sidecar = TransactionJournal.sidecar_path_for(zp)
    assert sidecar.exists()
    j_data = json.loads(sidecar.read_text(encoding="utf-8"))
    assert len(j_data["completed_members"]) == 1
    assert not list(out_dir.rglob("*.unpack_part"))
    assert zp.stat().st_size > 0

    # 3. After space is freed, resume completes cleanly and verifies all bytes
    assert main([str(zp), "-o", str(out_dir), "--min-headroom", "0", "-q"]) == 0
    assert not sidecar.exists()
    assert zp.stat().st_size == 0
    for name, expected in members.items():
        _assert_bytes_match_hashes((out_dir / name).read_bytes(), expected)
