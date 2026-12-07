import zipfile

import pytest

from zeroextract.formats.zip_reverse import ZipReverseExtractor
from zeroextract.safety.journal import TransactionJournal


def setup_batch(tmp_path):
    archive = tmp_path / "input.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for i in range(4):
            zf.writestr(f"{i}.txt", bytes([i]) * 100)
    extractor = ZipReverseExtractor(archive)
    entries = extractor.scan_central_directory()
    journal_path = tmp_path / "journal.json"
    journal = TransactionJournal(archive, journal_path)
    journal.load_or_create()
    return archive, extractor, entries, journal, journal_path


def test_batch_completion_is_durable_before_source_truncation(tmp_path):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    original_size = archive.stat().st_size
    sizes = []

    def commit(batch):
        assert archive.stat().st_size == original_size
        journal.commit_zip_batch(batch)
        sizes.append(len(batch))
        assert len(TransactionJournal.validate_existing_file(journal_path)["completed_members"]) == len(batch)

    extractor.extract_all(tmp_path / "out", journal_path=journal_path,
                          on_batch_start=journal.begin_zip_batch, on_batch_committed=commit)
    assert sizes == [len(entries)]
    assert archive.stat().st_size == 0
    journal.close(success=True)


def test_interrupted_batch_keeps_source_and_durable_intent(tmp_path, monkeypatch):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    original = archive.read_bytes()
    real_extract = extractor.extract_entry
    count = 0

    def fail_second(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            raise InterruptedError("simulated interruption")
        return real_extract(*args, **kwargs)

    monkeypatch.setattr(extractor, "extract_entry", fail_second)
    with pytest.raises(InterruptedError):
        extractor.extract_all(tmp_path / "out", journal_path=journal_path,
                              on_batch_start=journal.begin_zip_batch,
                              on_batch_committed=journal.commit_zip_batch)
    state = TransactionJournal.validate_existing_file(journal_path)
    assert archive.read_bytes() == original
    assert len(state["pending_zip_batch"]) == len(entries)
    assert state["completed_members"] == {}
    assert len(list((tmp_path / "out").glob("*.txt"))) == 1
    journal.close()


def test_low_space_falls_back_to_single_entries(tmp_path, monkeypatch):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    monkeypatch.setattr("zeroextract.fs.headroom.HeadroomMonitor.get_free_space", lambda *_: 0)
    batches = []

    def begin(batch):
        batches.append(len(batch))
        journal.begin_zip_batch(batch)

    extractor.extract_all(tmp_path / "out", journal_path=journal_path,
                          on_batch_start=begin, on_batch_committed=journal.commit_zip_batch,
                          batch_min_headroom=1000)
    assert batches == [1] * len(entries)
    journal.close(success=True)


def test_failed_completion_checkpoint_never_truncates(tmp_path, monkeypatch):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    original = archive.read_bytes()
    import zeroextract.safety.journal as journal_module
    replace = journal_module.durable_replace

    def fail_commit(batch):
        monkeypatch.setattr(journal_module, "durable_replace", lambda *_: (_ for _ in ()).throw(OSError("disk error")))
        journal.commit_zip_batch(batch)

    with pytest.raises(OSError):
        extractor.extract_all(tmp_path / "out", journal_path=journal_path,
                              on_batch_start=journal.begin_zip_batch, on_batch_committed=fail_commit)
    assert archive.read_bytes() == original
    state = TransactionJournal.validate_existing_file(journal_path)
    assert len(state["pending_zip_batch"]) == len(entries)
    assert state["completed_members"] == {}
    monkeypatch.setattr(journal_module, "durable_replace", replace)
    journal.close()


def test_recovery_records_only_verified_pending_entries(tmp_path):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    journal.begin_zip_batch(entries)
    journal.resolve_zip_batch(entries[:1])
    state = TransactionJournal.validate_existing_file(journal_path)
    assert state["pending_zip_batch"] == []
    assert list(state["completed_members"]) == [journal.entry_record_id(entries[0].filename, entries[0].local_header_offset)]
    journal.close(success=True)


def test_resume_after_interrupted_batch(tmp_path, monkeypatch):
    archive, extractor, entries, journal, journal_path = setup_batch(tmp_path)
    out = tmp_path / "out"
    original_extract = extractor.extract_entry
    count = 0

    def stop_after_one(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            raise InterruptedError("stop")
        return original_extract(*args, **kwargs)

    monkeypatch.setattr(extractor, "extract_entry", stop_after_one)
    with pytest.raises(InterruptedError):
        extractor.extract_all(out, journal_path=journal_path,
                              on_batch_start=journal.begin_zip_batch,
                              on_batch_committed=journal.commit_zip_batch)
    journal.close()
    resumed = TransactionJournal(archive, journal_path)
    state = resumed.load_or_create()
    assert len(state["pending_zip_batch"]) == len(entries)
    # Simulate the caller's size/CRC verification of the one published output.
    from zeroextract.formats.zip_reverse import verify_extracted_output
    verified = [e for e in entries if verify_extracted_output(out / e.filename, e.uncompressed_size, e.crc32)]
    assert len(verified) == 1
    resumed.resolve_zip_batch(verified)
    ZipReverseExtractor(archive, entries=entries).extract_all(
        out, journal_path=journal_path, completed_members=resumed.completed_members,
        on_batch_start=resumed.begin_zip_batch, on_batch_committed=resumed.commit_zip_batch,
    )
    assert archive.stat().st_size == 0
    assert all((out / f"{i}.txt").read_bytes() == bytes([i]) * 100 for i in range(4))
    resumed.close(success=True)
