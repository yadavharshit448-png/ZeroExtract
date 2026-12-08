"""CLI integration for interrupted ZIP batch recovery."""

import json
from pathlib import Path
import zipfile

import pytest

from zeroextract.cli.main import main
from zeroextract.formats.zip_reverse import ZipReverseExtractor
from zeroextract.safety.journal import TransactionJournal


@pytest.mark.parametrize("modified_output", [False, True])
def test_cli_recovers_only_verified_pending_outputs(tmp_path, monkeypatch, modified_output):
    archive = tmp_path / "input.zip"
    destination = tmp_path / "out"
    files = {f"f{idx}.txt": bytes([idx]) * 4096 for idx in range(1, 5)}
    with zipfile.ZipFile(archive, "w") as source:
        for name, data in files.items():
            source.writestr(name, data)
    original = archive.read_bytes()
    args = [str(archive), "-o", str(destination), "--min-headroom", "0", "--quiet"]
    real_extract = ZipReverseExtractor.extract_entry
    count = 0

    def stop_after_one(*args, **kwargs):
        nonlocal count
        if count:
            raise InterruptedError()
        count += 1
        return real_extract(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(ZipReverseExtractor, "extract_entry", stop_after_one)
        assert main(args) == 130

    journal = TransactionJournal.sidecar_path_for(archive)
    assert json.loads(journal.read_text())["pending_zip_batch"]
    assert archive.read_bytes() == original
    published = list(destination.iterdir())
    assert len(published) == 1
    if modified_output:
        published[0].write_bytes(b"modified")
        assert main(args) == 1
        assert archive.read_bytes() == original
        assert published[0].read_bytes() == b"modified"
    else:
        assert main([*args, "--dry-run"]) == 0
        assert archive.read_bytes() == original
        assert main(args) == 0
        assert not journal.exists()
        assert archive.stat().st_size == 0
        assert {file.name: file.read_bytes() for file in destination.iterdir()} == files
