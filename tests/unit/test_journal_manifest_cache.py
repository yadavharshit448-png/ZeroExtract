import json

import pytest

from zeroextract.safety.journal import TransactionJournal


def test_manifest_cache_isolated_and_reloaded(tmp_path):
    path = tmp_path / "journal.json"
    journal = TransactionJournal(tmp_path / "archive.zip", path)
    journal.load_or_create()
    entries = [{"filename": 'snow☃".txt', "extra": {"values": [1]}}]
    journal.set_planned_entries(entries)
    entries[0]["extra"]["values"].append(2)
    journal.get_planned_entries()[0]["extra"]["values"].append(3)
    journal.mark_completed('snow☃".txt', 7, 9, flush=True, record_id="2:snow")
    assert json.loads(path.read_text(encoding="utf-8")) == journal._build_state_dict()
    assert journal.get_planned_entries()[0]["extra"]["values"] == [1]
    journal.close()

    resumed = TransactionJournal(tmp_path / "archive.zip", path)
    state = resumed.load_or_create()
    state["planned_entries"][0]["extra"]["values"].append(4)
    resumed.mark_completed('snow☃".txt', 8, 10, flush=True, record_id="2:snow")
    assert json.loads(path.read_text(encoding="utf-8")) == resumed._build_state_dict()
    assert resumed.completed_members["2:snow"]["uncompressed_size"] == 8
    resumed.close(success=True)


def test_manifest_cache_survives_failed_commit_and_retry(tmp_path, monkeypatch):
    path = tmp_path / "journal.json"
    journal = TransactionJournal(tmp_path / "archive.zip", path)
    journal.load_or_create()
    journal.set_planned_entries([{"filename": "file"}])
    import zeroextract.safety.journal as module
    replace = module.durable_replace
    monkeypatch.setattr(module, "durable_replace", lambda *_: (_ for _ in ()).throw(OSError("failure")))
    with pytest.raises(OSError):
        journal.mark_completed("file", 1, 2, flush=True)
    assert json.loads(path.read_text(encoding="utf-8"))["completed_members"] == {}
    monkeypatch.setattr(module, "durable_replace", replace)
    journal.flush()
    assert json.loads(path.read_text(encoding="utf-8")) == journal._build_state_dict()
    journal.close(success=True)
