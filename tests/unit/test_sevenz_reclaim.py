import hashlib
import lzma
import os
import struct
import sys
import zlib
from pathlib import Path

import pytest

from zeroextract.formats.sevenz_index import read_archive_index
from zeroextract.formats.sevenz_reclaim import extract_reclaim
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError


def number(n):
    if n < 128:
        return bytes([n])
    for width in range(1, 8):
        if n < (1 << (7 + 7 * width)):
            return bytes([((0xff << (8 - width)) & 0xff) | (n >> (8 * width))]) + (n & ((1 << (8 * width)) - 1)).to_bytes(width, 'little')
    return b'\xff' + n.to_bytes(8, 'little')


def create_archive(path):
    data = [os.urandom(256 * 1024), os.urandom(256 * 1024)]
    packed = [lzma.compress(x, format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA2, 'dict_size': 1 << 20}]) for x in data]
    info = (b'\x06\x00\x02\x09' + b''.join(number(len(x)) for x in packed) +
            b'\x00\x07\x0b\x02\x00' + b'\x01\x21\x21\x01\x10' * 2 + b'\x0c' +
            b''.join(number(len(x)) for x in data) + b'\x00\x08\x0a\x01' +
            b''.join(struct.pack('<I', zlib.crc32(x)) for x in data) + b'\x00\x00')
    names = b'\x00' + 'one.bin\x00two.bin\x00'.encode('utf-16-le')
    header = b'\x01\x04' + info + b'\x05\x02\x11' + number(len(names)) + names + b'\x00\x00'
    body = b''.join(packed)
    start = struct.pack('<QQI', len(body), len(header), zlib.crc32(header))
    path.write_bytes(b'7z\xbc\xaf\x27\x1c\x00\x04' + struct.pack('<I', zlib.crc32(start)) + start + body + header)
    return data


@pytest.fixture
def case(tmp_path):
    if not (sys.platform == 'win32' or sys.platform.startswith('linux')):
        pytest.skip('reclaim worker supports Windows and Linux')
    archive = tmp_path / 'input.7z'
    values = create_archive(archive)
    root = tmp_path / 'out'
    root.mkdir()
    if not SparsePuncher().is_sparse_supported(archive):
        pytest.skip('sparse operations unavailable')
    return archive, root, values


def test_actual_sparse_reclaim_and_resume(case):
    archive, root, values = case
    saved = []
    assert extract_reclaim(archive, root, saved_cb=saved.append) == 2
    assert sum(saved) >= 65536
    assert [(root / n).read_bytes() for n in ('one.bin', 'two.bin')] == values
    assert extract_reclaim(archive, root) == 2


class FailOnce(SparsePuncher):
    def __init__(self, after=False):
        super().__init__()
        self.after = after

    def punch_hole(self, *args, **kwargs):
        if self.after:
            super().punch_hole(*args, **kwargs)
        raise OSError('injected punch interruption')


@pytest.mark.parametrize('after', [False, True])
def test_resume_after_interrupted_punch(case, after):
    archive, root, values = case
    with pytest.raises(OSError, match='injected'):
        extract_reclaim(archive, root, puncher=FailOnce(after))
    assert (root / 'one.bin').read_bytes() == values[0]
    assert extract_reclaim(archive, root) == 2
    assert (root / 'two.bin').read_bytes() == values[1]


def test_resume_rejects_modified_output_before_next_punch(case):
    archive, root, values = case
    with pytest.raises(OSError, match='injected'):
        extract_reclaim(archive, root, puncher=FailOnce(True))
    second = read_archive_index(archive)[1].stream
    with archive.open('rb') as f:
        f.seek(second.offset)
        before = hashlib.sha256(f.read(second.packed_size)).digest()
    (root / 'one.bin').write_bytes(b'changed')
    with pytest.raises(CorruptionError, match='changed'):
        extract_reclaim(archive, root)
    with archive.open('rb') as f:
        f.seek(second.offset)
        assert hashlib.sha256(f.read(second.packed_size)).digest() == before


def test_rejects_corrupt_second_stream_before_reclaim(case):
    archive, root, values = case
    stream = read_archive_index(archive)[1].stream
    with archive.open('r+b') as f:
        f.seek(stream.offset + 30)
        b = f.read(1)
        f.seek(-1, 1)
        f.write(bytes([b[0] ^ 1]))
    before = archive.read_bytes()
    with pytest.raises(CorruptionError):
        extract_reclaim(archive, root)
    assert archive.read_bytes() == before
    assert not list(root.iterdir())


def test_resume_after_output_publish_before_checkpoint(case, monkeypatch):
    import zeroextract.formats.sevenz_reclaim as reclaim
    archive, root, values = case
    original = reclaim.stage_manifest
    calls = 0
    def fail_checkpoint(path, state):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError('injected checkpoint interruption')
        return original(path, state)
    monkeypatch.setattr(reclaim, 'stage_manifest', fail_checkpoint)
    before = archive.read_bytes()
    with pytest.raises(OSError, match='checkpoint'):
        extract_reclaim(archive, root)
    assert archive.read_bytes() == before
    assert (root / 'one.bin').read_bytes() == values[0]
    monkeypatch.setattr(reclaim, 'stage_manifest', original)
    assert extract_reclaim(archive, root) == 2
    assert (root / 'two.bin').read_bytes() == values[1]


def test_rejects_tampered_manifest(case):
    archive, root, _ = case
    with pytest.raises(OSError, match='injected'):
        extract_reclaim(archive, root, puncher=FailOnce(True))
    journal = archive.with_name('.' + archive.name + '.7z-reclaim-journal.json')
    text = journal.read_text(encoding='utf-8')
    journal.write_text(text.replace('"completed":1', '"completed":2'), encoding='utf-8')
    with pytest.raises(CorruptionError, match='authentication'):
        extract_reclaim(archive, root)


def test_readonly_preflight_reports_budget_without_mutation(case):
    from zeroextract.formats.sevenz_reclaim import inspect_reclaim
    archive, root, values = case
    before = hashlib.sha256(archive.read_bytes()).digest()
    report = inspect_reclaim(archive, root)
    assert report['members'] == 2 and not report['resume']
    assert report['required_bytes'] > 0 and report['estimated_reclaim_bytes'] >= 65536
    assert hashlib.sha256(archive.read_bytes()).digest() == before
    assert not list(root.iterdir())
    assert not archive.with_name('.' + archive.name + '.7z-reclaim-journal.json').exists()


def test_insufficient_budget_fails_before_creating_recovery(case, monkeypatch):
    import errno
    import shutil
    archive, root, _ = case
    usage = shutil.disk_usage(root)
    monkeypatch.setattr(shutil, 'disk_usage', lambda _: usage._replace(free=0))
    before = hashlib.sha256(archive.read_bytes()).digest()
    with pytest.raises(OSError) as error:
        extract_reclaim(archive, root)
    assert error.value.errno == errno.ENOSPC
    assert hashlib.sha256(archive.read_bytes()).digest() == before
    assert not list(root.iterdir())
    assert not archive.with_name('.' + archive.name + '.7z-reclaim-journal.json').exists()


def test_concurrent_reclaimer_is_rejected(case):
    from zeroextract.formats.sevenz_reclaim import _operation_lock
    archive, root, _ = case
    before = hashlib.sha256(archive.read_bytes()).digest()
    with _operation_lock(archive):
        with pytest.raises(CorruptionError, match='active'):
            extract_reclaim(archive, root)
    assert hashlib.sha256(archive.read_bytes()).digest() == before
    assert not list(root.iterdir())


def test_killed_staging_process_can_resume(case):
    import subprocess
    import time
    archive, root, values = case
    marker = root.parent / 'stage-started'
    script = r"""
import os, sys, time
from pathlib import Path
from zeroextract.formats import sevenz_reclaim as r
original = r.decode_stream
def slow(source, stream, sink, **kwargs):
    if sink.out is not None:
        sink.write(b'partial')
        Path(sys.argv[3]).write_text('ready')
        time.sleep(60)
    return original(source, stream, sink, **kwargs)
r.decode_stream = slow
r.extract_reclaim(sys.argv[1], sys.argv[2])
"""
    process = subprocess.Popen([sys.executable, '-c', script, str(archive), str(root), str(marker)])
    try:
        deadline = time.monotonic() + 30
        while not marker.exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.05)
        assert marker.exists(), 'child did not enter staging'
    finally:
        process.kill()
        process.wait(timeout=10)
    assert list(root.glob('.zeroextract-*.unpack_part'))
    assert extract_reclaim(archive, root) == 2
    assert [(root / n).read_bytes() for n in ('one.bin', 'two.bin')] == values


def test_replaced_open_source_handle_is_rejected(tmp_path):
    from zeroextract.formats.sevenz_reclaim import _verify_handle
    first = tmp_path / 'first'
    second = tmp_path / 'second'
    first.write_bytes(b'abc')
    second.write_bytes(b'abc')
    with second.open('rb') as handle:
        with pytest.raises(CorruptionError, match='identity'):
            _verify_handle(first, handle)


def test_resume_budget_reuses_space_released_before_next_output(case, monkeypatch):
    import shutil
    from zeroextract.formats.sevenz_reclaim import inspect_reclaim
    archive, root, values = case
    with pytest.raises(OSError, match='injected'):
        extract_reclaim(archive, root, puncher=FailOnce(False), min_headroom=0)
    report = inspect_reclaim(archive, root, min_headroom=0)
    remaining = len(values[1])
    assert report['resume']
    assert report['required_bytes'] < remaining
    assert report['estimated_reclaim_bytes'] > 0

    actual_usage = shutil.disk_usage(root)
    free = [report['required_bytes']]
    monkeypatch.setattr(shutil, 'disk_usage', lambda _: actual_usage._replace(free=free[0]))
    assert inspect_reclaim(archive, root, min_headroom=0)['fits']
    def account_reclaimed(amount):
        free[0] += amount
    assert extract_reclaim(archive, root, min_headroom=0, saved_cb=account_reclaimed) == 2
    assert [(root / n).read_bytes() for n in ('one.bin', 'two.bin')] == values


def test_reclaim_headroom_validation(case):
    from zeroextract.formats.sevenz_reclaim import inspect_reclaim
    archive, root, _ = case
    with pytest.raises(ValueError, match='min_headroom'):
        inspect_reclaim(archive, root, min_headroom=-1)


def test_cli_dry_run_reclaim_and_refuse_ordinary_extraction_afterward(case, capsys):
    import json

    from zeroextract.cli.main import main
    from zeroextract.formats.sevenz_reclaim import reclaim_journal_path

    archive, root, values = case
    before = archive.read_bytes()
    args = [str(archive), "-o", str(root), "--reclaim-7z", "--min-headroom", "0"]
    assert main([*args, "--dry-run", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)[0]
    assert report["strategy"] == "sevenz_reclaim"
    assert report["total_uncompressed_bytes"] == sum(map(len, values))
    assert report["filesystem_budgets"][0]["reclaimed_bytes"] > 0
    assert archive.read_bytes() == before
    assert not reclaim_journal_path(archive).exists()
    assert list(root.iterdir()) == []

    assert main([*args, "-q"]) == 0
    assert archive.read_bytes() != before
    assert [(root / name).read_bytes() for name in ("one.bin", "two.bin")] == values
    assert reclaim_journal_path(archive).is_file()
    second_out = archive.parent / "ordinary"
    assert main([str(archive), "-o", str(second_out), "--keep-archive"]) == 1
    assert not second_out.exists()
    assert main([*args, "-q"]) == 0
    assert main([str(archive), "--reclaim-7z", "--min-headroom", "0", "-q"]) == 0
