from dataclasses import asdict
from pathlib import Path
import zlib
import zipfile

import pytest

from zeroextract.app.zip_restore import restore_remaining_zip
from zeroextract.formats.zip_reverse import ZipReverseExtractor
from zeroextract.safety.exceptions import JournalError
from zeroextract.safety.journal import TransactionJournal


def paused(tmp_path):
    archive = tmp_path / 'input.zip'
    output = tmp_path / 'files'
    output.mkdir()
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('first.bin', b'a' * 2000000, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr('second.txt', b'already extracted', compress_type=zipfile.ZIP_STORED)
    entries = sorted(ZipReverseExtractor(str(archive)).scan_central_directory(), key=lambda e: e.local_header_offset)
    journal = TransactionJournal(archive, TransactionJournal.sidecar_path_for(archive))
    journal.set_planned_entries([asdict(entry) for entry in entries])
    last = entries[-1]
    journal.mark_completed(last.filename, last.uncompressed_size, last.crc32, flush=True,
                           record_id=journal.entry_record_id(last.filename, last.local_header_offset),
                           local_header_offset=last.local_header_offset)
    (output / last.filename).write_bytes(b'already extracted')
    with archive.open('r+b') as f:
        f.truncate(last.local_header_offset)
    return archive, output, Path(journal.journal_path), entries


def test_restores_remaining_without_changing_inputs(tmp_path):
    archive, output, journal, _ = paused(tmp_path)
    before = [p.read_bytes() for p in (archive, journal, output / 'second.txt')]
    dest = tmp_path / 'restored.zip'
    assert restore_remaining_zip(archive, output, dest) == 1
    with zipfile.ZipFile(dest) as z:
        assert z.namelist() == ['first.bin']
        assert z.testzip() is None
        assert z.read('first.bin') == b'a' * 2000000
    assert before == [p.read_bytes() for p in (archive, journal, output / 'second.txt')]
    with pytest.raises(FileExistsError):
        restore_remaining_zip(archive, output, dest)


def test_corrupt_payload_does_not_publish(tmp_path):
    archive, output, journal, entries = paused(tmp_path)
    with archive.open('r+b') as f:
        f.seek(entries[0].local_header_offset + 30 + len(entries[0].filename))
        f.write(b'\xff' * 8)
    with pytest.raises((JournalError, zlib.error)):
        restore_remaining_zip(archive, output, tmp_path / 'restored.zip')
    assert not (tmp_path / 'restored.zip').exists()
    assert not (tmp_path / 'restored.zip.unpack_part').exists()


def test_missing_remaining_member_rejected(tmp_path):
    archive, output, _, _ = paused(tmp_path)
    with archive.open('r+b') as f:
        f.truncate(5)
    with pytest.raises(JournalError, match='missing'):
        restore_remaining_zip(archive, output, tmp_path / 'restored.zip')
    assert not (tmp_path / 'restored.zip').exists()



def test_encrypted_member_is_rejected_before_staging(tmp_path):
    import json
    archive, output, journal, entries = paused(tmp_path)
    state = json.loads(journal.read_text(encoding='utf-8'))
    first = next(item for item in state['planned_entries'] if item['filename'] == 'first.bin')
    first['flag_bits'] |= 1
    journal.write_text(json.dumps(state), encoding='utf-8')
    with pytest.raises(JournalError, match='Encrypted'):
        restore_remaining_zip(archive, output, tmp_path / 'restored.zip')
    assert not (tmp_path / 'restored.zip.unpack_part').exists()


def test_existing_staging_file_is_not_overwritten(tmp_path):
    archive, output, _, _ = paused(tmp_path)
    stage = tmp_path / 'restored.zip.unpack_part'
    stage.write_bytes(b'keep me')
    with pytest.raises(FileExistsError):
        restore_remaining_zip(archive, output, tmp_path / 'restored.zip')
    assert stage.read_bytes() == b'keep me'


def test_restore_masks_unsafe_unix_modes_and_handles_cli(tmp_path):
    import json
    import stat
    from zeroextract.cli.main import main

    archive, output, journal, _ = paused(tmp_path)
    state = json.loads(journal.read_text(encoding='utf-8'))
    first = next(item for item in state['planned_entries'] if item['filename'] == 'first.bin')
    # Inject symlink file type + SUID/SGID/sticky bits and out-of-range DOS date.
    first['external_attr'] = ((stat.S_IFLNK | 0o4755) << 16) | 0x27
    first['mod_date'] = 0
    first['mod_time'] = 0
    journal.write_text(json.dumps(state), encoding='utf-8')

    dest = tmp_path / 'cli_restored.zip'
    assert main([str(archive), '-o', str(output), '--restore-zip', str(dest), '-q']) == 0
    with zipfile.ZipFile(dest) as z:
        info = z.getinfo('first.bin')
        unix_mode = (info.external_attr >> 16) & 0xFFFF
        assert stat.S_IFMT(unix_mode) == stat.S_IFREG
        assert (unix_mode & 0o7000) == 0
        assert (unix_mode & 0o777) == 0o755
        assert info.date_time[0] >= 1980
        assert z.read('first.bin') == b'a' * 2000000

    assert main([str(archive), '-o', str(output), '--restore-zip', str(archive), '-q']) == 1
