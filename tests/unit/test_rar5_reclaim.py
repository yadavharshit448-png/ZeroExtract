import os
from pathlib import Path
import subprocess
import zlib

import pytest

from zeroextract.formats.rar5_reclaim import extract_reclaim, inspect_reclaim
from zeroextract.formats.rar5_index import UnsupportedRar5
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError


@pytest.fixture
def case(tmp_path):
    winrar = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'WinRAR'
    rar, unrar = winrar / 'Rar.exe', winrar / 'UnRAR.exe'
    if not rar.is_file() or not unrar.is_file() or not SparsePuncher().is_sparse_supported(tmp_path):
        pytest.skip('Official RAR, UnRAR and sparse filesystem required')
    values = [os.urandom(300 * 1024) * 2 for _ in range(2)]
    files = [tmp_path / 'first.bin', tmp_path / 'second.bin']
    for path, data in zip(files, values):
        path.write_bytes(data)
    archive = tmp_path / 'archive.rar'
    subprocess.run([str(rar), 'a', '-idq', '-ma5', '-qo-', '-m3', '-ep', str(archive), *(str(p) for p in files)], check=True)
    out = tmp_path / 'out'
    out.mkdir()
    return archive, out, values, str(unrar)


def test_real_reclaim_and_resume(case):
    archive, out, values, decoder = case
    original = archive.read_bytes()
    report = inspect_reclaim(archive, out, decoder=decoder)
    assert report['members'] == 2 and report['estimated_reclaim_bytes'] >= 65536
    assert archive.read_bytes() == original and not list(out.iterdir())
    saved = []
    assert extract_reclaim(archive, out, decoder=decoder, saved_cb=saved.append) == 2
    assert sum(saved) >= 65536
    assert [(out / p).read_bytes() for p in ('first.bin', 'second.bin')] == values
    assert extract_reclaim(archive, out, decoder=decoder) == 2


class InterruptedPunch(SparsePuncher):
    def __init__(self, after):
        super().__init__()
        self.after = after
    def punch_hole(self, *args, **kwargs):
        if self.after:
            super().punch_hole(*args, **kwargs)
        raise OSError('interrupted punch')


@pytest.mark.parametrize('after', [False, True])
def test_resume_interrupted_punch(case, after):
    archive, out, values, decoder = case
    with pytest.raises(OSError, match='interrupted'):
        extract_reclaim(archive, out, decoder=decoder, puncher=InterruptedPunch(after))
    assert (out / 'first.bin').read_bytes() == values[0]
    assert extract_reclaim(archive, out, decoder=decoder) == 2
    assert (out / 'second.bin').read_bytes() == values[1]


def test_changed_output_blocks_reclaim(case):
    archive, out, _, decoder = case
    with pytest.raises(OSError):
        extract_reclaim(archive, out, decoder=decoder, puncher=InterruptedPunch(True))
    before = archive.read_bytes()
    (out / 'first.bin').write_bytes(b'changed')
    with pytest.raises(CorruptionError):
        extract_reclaim(archive, out, decoder=decoder)
    assert archive.read_bytes() == before


def test_interruption_after_publication_before_checkpoint(case, monkeypatch):
    import zeroextract.formats.rar5_reclaim as worker
    archive, out, values, decoder = case
    original = worker.stage_manifest
    calls = 0
    def fail(path, state):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError('checkpoint interruption')
        original(path, state)
    monkeypatch.setattr(worker, 'stage_manifest', fail)
    before = archive.read_bytes()
    with pytest.raises(OSError, match='checkpoint'):
        extract_reclaim(archive, out, decoder=decoder)
    assert archive.read_bytes() == before
    assert (out / 'first.bin').read_bytes() == values[0]
    monkeypatch.setattr(worker, 'stage_manifest', original)
    assert extract_reclaim(archive, out, decoder=decoder) == 2
    assert (out / 'second.bin').read_bytes() == values[1]


def test_corrupt_pending_member_fails_before_reclaim(case):
    from zeroextract.formats.rar5_index import scan_rar5
    archive, out, _, decoder = case
    with archive.open('r+b') as stream:
        second = scan_rar5(stream)[1]
        stream.seek(second.offset + 500)
        byte = stream.read(1)
        stream.seek(-1, 1)
        stream.write(bytes([byte[0] ^ 1]))
    before = archive.read_bytes()
    with pytest.raises(CorruptionError):
        extract_reclaim(archive, out, decoder=decoder)
    assert archive.read_bytes() == before and not list(out.iterdir())


def test_corrupt_pending_member_after_checkpoint_blocks_more_punching(case):
    from zeroextract.formats.rar5_index import scan_rar5
    archive, out, _, decoder = case
    with pytest.raises(OSError):
        extract_reclaim(archive, out, decoder=decoder, puncher=InterruptedPunch(True))
    with archive.open('r+b') as stream:
        second = scan_rar5(stream)[1]
        stream.seek(second.offset + 500)
        byte = stream.read(1)
        stream.seek(-1, 1)
        stream.write(bytes([byte[0] ^ 1]))
    before = archive.read_bytes()
    with pytest.raises(CorruptionError, match='changed'):
        extract_reclaim(archive, out, decoder=decoder)
    assert archive.read_bytes() == before


def test_recovery_manifest_tampering_fails(case):
    from zeroextract.formats.rar5_reclaim import reclaim_journal_path
    archive, out, _, decoder = case
    with pytest.raises(OSError):
        extract_reclaim(archive, out, decoder=decoder, puncher=InterruptedPunch(True))
    journal = reclaim_journal_path(archive)
    data = journal.read_text(encoding='utf-8')
    journal.write_text(data.replace('"completed":1', '"completed":2'), encoding='utf-8')
    with pytest.raises(CorruptionError, match='authentication'):
        extract_reclaim(archive, out, decoder=decoder)


def test_exclusive_operation_lock(case):
    from zeroextract.formats.rar5_reclaim import _operation_lock
    archive, out, _, decoder = case
    with _operation_lock(archive):
        with pytest.raises(CorruptionError, match='active'):
            extract_reclaim(archive, out, decoder=decoder)


def test_killed_during_staging_resumes(case):
    import sys
    import time
    archive, out, values, decoder = case
    marker = out.parent / 'started'
    script = r'''
import sys, time
from pathlib import Path
from zeroextract.formats import rar5_reclaim as r
original = r._decode
def slow(decoder, archive, member, output, cancel):
    if output is not None:
        output.write(b'partial')
        Path(sys.argv[4]).write_text('ready')
        time.sleep(60)
    return original(decoder, archive, member, output, cancel)
r._decode = slow
r.extract_reclaim(sys.argv[1], sys.argv[2], decoder=sys.argv[3])
'''
    process = subprocess.Popen([sys.executable, '-c', script, str(archive), str(out), decoder, str(marker)])
    try:
        deadline = time.monotonic() + 30
        while not marker.exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.05)
        assert marker.exists()
    finally:
        process.kill()
        process.wait(timeout=10)
    assert list(out.glob('.zeroextract-*.unpack_part'))
    assert extract_reclaim(archive, out, decoder=decoder) == 2
    assert [(out / n).read_bytes() for n in ('first.bin', 'second.bin')] == values


def test_cli_dry_run_reclaim_rar_and_refuse_ordinary_extraction_afterward(case, capsys):
    import json
    from zeroextract.cli.main import main
    from zeroextract.formats.rar5_reclaim import reclaim_journal_path

    archive, out, values, _ = case
    before = archive.read_bytes()
    args = [str(archive), "-o", str(out), "--reclaim-rar", "--min-headroom", "0"]
    assert main([*args, "--dry-run", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)[0]
    assert report["strategy"] == "rar5_reclaim"
    assert report["total_uncompressed_bytes"] == sum(map(len, values))
    assert report["filesystem_budgets"][0]["reclaimed_bytes"] > 0
    assert archive.read_bytes() == before
    assert not reclaim_journal_path(archive).exists()
    assert list(out.iterdir()) == []

    assert main([*args, "-q"]) == 0
    assert archive.read_bytes() != before
    assert [(out / name).read_bytes() for name in ("first.bin", "second.bin")] == values
    assert reclaim_journal_path(archive).is_file()
    second_out = archive.parent / "ordinary"
    assert main([str(archive), "-o", str(second_out), "--keep-archive"]) == 1
    assert not second_out.exists()
    # Resuming without -o resolves the destination from the reclaim journal.
    assert main([str(archive), "--reclaim-rar", "--min-headroom", "0", "-q"]) == 0
