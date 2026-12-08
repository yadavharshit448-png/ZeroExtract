import io
import tarfile
import threading
from pathlib import Path

import pytest

from zeroextract.formats.tar_native import extract_tar, plan_tar
from zeroextract.safety.exceptions import CorruptionError


def make_tar(path, mode='w', entries=None):
    entries = entries if entries is not None else [('folder/', None), ('folder/file.txt', b'hello' * 1000)]
    with tarfile.open(path, mode) as tf:
        for name, content in entries:
            info = tarfile.TarInfo(name)
            if content is None:
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                info.size = len(content)
                tf.addfile(info, io.BytesIO(content))


@pytest.mark.parametrize('mode', ['w', 'w:gz', 'w:bz2', 'w:xz'])
def test_extract_formats_and_preserve_source(tmp_path, mode):
    archive = tmp_path / 'archive.tar'
    output = tmp_path / 'output'
    make_tar(archive, mode)
    original = archive.read_bytes()
    plan = plan_tar(archive, output)
    assert plan.total_size == 5000
    updates = []
    assert extract_tar(archive, output, progress_cb=lambda *args: updates.append(args)) == 1
    assert (output / 'folder' / 'file.txt').read_bytes() == b'hello' * 1000
    assert archive.read_bytes() == original
    assert updates[-1][1:3] == (5000, 5000)


@pytest.mark.parametrize('name', ['../outside', '/absolute', 'C:/evil', 'a/../../x', 'foo:bar'])
def test_reject_unsafe_names_before_writes(tmp_path, name):
    archive = tmp_path / 'a.tar'
    make_tar(archive, entries=[('safe', b'ok'), (name, b'bad')])
    with pytest.raises(CorruptionError):
        extract_tar(archive, tmp_path / 'output')
    assert not (tmp_path / 'output').exists()


def test_reject_links_before_writes(tmp_path):
    archive = tmp_path / 'a.tar'
    with tarfile.open(archive, 'w') as tf:
        info = tarfile.TarInfo('link')
        info.type = tarfile.SYMTYPE
        info.linkname = 'target'
        tf.addfile(info)
    with pytest.raises(CorruptionError):
        extract_tar(archive, tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_collisions_and_cancellation(tmp_path):
    archive = tmp_path / 'a.tar'
    make_tar(archive, entries=[('file', b'x' * 2000000)])
    output = tmp_path / 'output'
    event = threading.Event()
    def stop(*args):
        event.set()
    with pytest.raises(InterruptedError):
        extract_tar(archive, output, cancel_event=event, progress_cb=stop)
    assert not (output / 'file').exists()
    assert not (output / 'file.unpack_part').exists()
    (output / 'file').write_bytes(b'existing')
    with pytest.raises(FileExistsError):
        extract_tar(archive, output)
    assert (output / 'file').read_bytes() == b'existing'


def test_bad_gzip_trailer_rejected_before_writes(tmp_path):
    archive = tmp_path / 'a.tar.gz'
    make_tar(archive, 'w:gz')
    data = bytearray(archive.read_bytes())
    data[-8] ^= 1
    archive.write_bytes(data)
    with pytest.raises(CorruptionError):
        extract_tar(archive, tmp_path / 'output')
    assert not (tmp_path / 'output').exists()


def test_duplicate_and_source_collision(tmp_path):
    archive = tmp_path / 'a.tar'
    make_tar(archive, entries=[('same', b'a'), ('same', b'b')])
    with pytest.raises(FileExistsError):
        plan_tar(archive, tmp_path / 'output')
    make_tar(archive, entries=[('a.tar', b'oops')])
    with pytest.raises(CorruptionError):
        plan_tar(archive, tmp_path)


def test_tar_gzip_via_cli_and_archive_browser(tmp_path):
    import io

    from zeroextract.app.inspect import inspect_archive
    from zeroextract.app.preflight import run_preflight
    from zeroextract.cli.main import main

    archive = tmp_path / "project.tar.gz"
    with tarfile.open(archive, "w:gz") as output:
        data = b"archive test\n"
        member = tarfile.TarInfo("readme.txt")
        member.size = len(data)
        output.addfile(member, io.BytesIO(data))

    before = archive.read_bytes()
    report = run_preflight(archive)
    assert report.ok and report.strategy == "tar_retain"
    assert report.reclamation_mode == "retain_source"
    assert inspect_archive(archive).entries[0].name == "readme.txt"
    assert main([str(archive), "--dry-run"]) == 0
    assert not (tmp_path / "project").exists()
    assert main([str(archive)]) == 0
    assert (tmp_path / "project" / "readme.txt").read_bytes() == data
    assert archive.read_bytes() == before
