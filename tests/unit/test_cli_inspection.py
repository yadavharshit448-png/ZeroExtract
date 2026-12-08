"""Read-only CLI inspection and machine-readable reports."""

import json
import zipfile

from zeroextract.cli.main import main


def test_list_json_reports_entries_without_extracting(tmp_path, capsys):
    archive = tmp_path / "game.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("preview.txt", b"content")
    original = archive.read_bytes()

    assert main([str(archive), "--list", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[0]["format"] == "zip"
    assert result[0]["entries"] == [
        {"name": "preview.txt", "size": 7, "packed_size": 7, "is_dir": False}
    ]
    assert archive.read_bytes() == original
    assert list(tmp_path.iterdir()) == [archive]


def test_preflight_json_includes_success_and_error(tmp_path, capsys):
    archive = tmp_path / "game.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("preview.txt", b"content")
    original = archive.read_bytes()

    assert main([str(archive), str(tmp_path / "missing.zip"), "--dry-run", "--json", "-v"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert len(result) == 2
    assert result[0]["ok"] and result[0]["required_by_filesystem"]
    assert not result[1]["ok"] and result[1]["errors"]
    assert archive.read_bytes() == original
    assert list(tmp_path.iterdir()) == [archive]
