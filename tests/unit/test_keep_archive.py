"""Behavior of archive-preserving ZIP extraction through the real CLI."""

import hashlib
from pathlib import Path
import zipfile

import pytest

from zeroextract.app.preflight import run_preflight
from zeroextract.cli.main import main
from zeroextract.fs.headroom import HeadroomMonitor


@pytest.fixture
def sample_zip(tmp_path):
    source = tmp_path / "files.zip"
    with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("folder/", b"")
        archive.writestr("folder/readme.txt", b"Read me.\n")
        archive.writestr("empty.txt", b"")
    return source


def test_keep_archive_dry_run_and_extract(sample_zip, tmp_path):
    output = tmp_path / "out"
    original_sha = hashlib.sha256(sample_zip.read_bytes()).digest()
    args = [str(sample_zip), "-o", str(output), "--keep-archive"]
    assert main([*args, "--dry-run"]) == 0
    assert not output.exists()
    assert main(args) == 0
    assert (output / "folder/readme.txt").read_bytes() == b"Read me.\n"
    assert (output / "empty.txt").read_bytes() == b""
    assert hashlib.sha256(sample_zip.read_bytes()).digest() == original_sha
    assert set(tmp_path.iterdir()) == {sample_zip, output}


def test_keep_archive_refuses_insufficient_destination_space(sample_zip, tmp_path, monkeypatch):
    monkeypatch.setattr(HeadroomMonitor, "get_free_space", lambda self, path: 4096)
    output = tmp_path / "out"
    report = run_preflight(sample_zip, output, keep_archive=True, min_headroom=0)
    assert not report.ok
    assert report.reclamation_mode == "retain_source"
    assert report.first_over_budget is not None
    assert not output.exists()
    with zipfile.ZipFile(sample_zip) as archive:
        assert archive.testzip() is None


def test_keep_archive_refuses_existing_output_without_mutation(sample_zip, tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    (output / "empty.txt").write_bytes(b"existing")
    original = sample_zip.read_bytes()
    assert main([str(sample_zip), "-o", str(output), "--keep-archive"]) == 1
    assert (output / "empty.txt").read_bytes() == b"existing"
    assert not (output / "folder").exists()
    assert sample_zip.read_bytes() == original


def test_keep_archive_reports_busy_as_failure(sample_zip, tmp_path):
    from zeroextract.cli.main import _acquire_archive_lock

    output = tmp_path / "out"
    with _acquire_archive_lock(sample_zip.resolve()) as locked:
        assert locked
        assert main([str(sample_zip), "-o", str(output), "--keep-archive"]) == 1
    assert not output.exists()


def test_atomic_output_promotion_preserves_existing_file(tmp_path):
    from zeroextract.safety.publish import staged_new_file

    target = tmp_path / "out"
    with pytest.raises(FileExistsError):
        with staged_new_file(target) as stage:
            stage.write(b"new")
            target.write_bytes(b"existing")
    assert target.read_bytes() == b"existing"
    assert sorted(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("split_format", ["pkware", "numbered"])
def test_keep_split_zip_preserves_every_part(tmp_path, split_format):
    from tests.fixtures.archive_builder import create_multi_part_zip

    source = tmp_path / "split.zip"
    content = b"x" * 50_000
    volumes = create_multi_part_zip(
        source, {"folder/file.txt": content}, max_volume_size=16384, split_format=split_format,
        compression=zipfile.ZIP_STORED,
    )
    before = {part: part.read_bytes() for part in map(Path, volumes)}
    assert len(before) > 1
    output = tmp_path / "out"
    args = [str(volumes[-1]), "-o", str(output), "--keep-archive"]
    assert main([*args, "--dry-run"]) == 0
    assert not output.exists()
    assert main(args) == 0
    assert (output / "folder/file.txt").read_bytes() == content
    assert all(part.read_bytes() == data for part, data in before.items())
