"""Unit tests for v0.1.1+ features: 7z sparse extraction, passwords, Linux fallocate, GUI/CLI polish."""

from __future__ import annotations

import ctypes
import io
import os
from pathlib import Path
import struct
import sys
import threading
import unittest
from unittest.mock import MagicMock, patch
import zipfile
import zlib

import pytest

from zeroextract.cli.gui import _format_bytes_human, _parse_drop_paths
from zeroextract.cli.main import create_parser, extract_single_archive, main
from zeroextract.cli.ui import TerminalUI
from zeroextract.formats.sevenz_sparse import (
    SEVENZ_SIGNATURE,
    SevenZSparseExtractor,
    is_7z_file,
    parse_7z_slt_output,
)
from zeroextract.formats.zip_reverse import ZipFormatError, ZipReverseExtractor
from zeroextract.fs.sparse import FALLOC_FL_KEEP_SIZE, FALLOC_FL_PUNCH_HOLE, SparseError, SparsePuncher
from zeroextract.fs.truncator import ReverseTruncator
from zeroextract.safety.preverify import PreflightShield


def _build_zipcrypto_zip(path: Path, filename: str, data: bytes, password: str) -> None:
    """Builds a valid ZipCrypto-encrypted ZIP file in pure Python."""
    crc = zlib.crc32(data) & 0xFFFFFFFF
    comp_data = zlib.compress(data)[2:-4]  # raw DEFLATE

    # PKWARE ZipCrypto key schedule
    k0, k1, k2 = 0x12345678, 0x23456789, 0x34567890

    def update(c: int) -> None:
        nonlocal k0, k1, k2
        k0 = (~zlib.crc32(bytes([c]), ~k0)) & 0xFFFFFFFF
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = (~zlib.crc32(bytes([(k1 >> 24) & 0xFF]), ~k2)) & 0xFFFFFFFF

    def encrypt_byte(b: int) -> int:
        temp = (k2 | 2) & 0xFFFF
        key = ((temp * (temp ^ 1)) >> 8) & 0xFF
        update(b)
        return b ^ key

    for ch in password.encode("utf-8"):
        update(ch)

    # 12-byte encryption header ending with high byte of CRC32
    hdr_plain = bytes([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, (crc >> 24) & 0xFF])
    enc_stream = bytes(encrypt_byte(b) for b in hdr_plain) + bytes(encrypt_byte(b) for b in comp_data)

    fn_bytes = filename.encode("utf-8")
    lfh = struct.pack(
        "<4s5H3I2H",
        b"PK\x03\x04",
        20,  # version needed
        0x0001,  # flag bit 0: encrypted
        8,  # DEFLATE
        0,  # mod_time
        0,  # mod_date
        crc,
        len(enc_stream),
        len(data),
        len(fn_bytes),
        0,
    ) + fn_bytes

    cd_offset = len(lfh) + len(enc_stream)
    cdfh = struct.pack(
        "<4s6H3I5H2I",
        b"PK\x01\x02",
        20,
        20,
        0x0001,
        8,
        0,
        0,
        crc,
        len(enc_stream),
        len(data),
        len(fn_bytes),
        0,
        0,
        0,
        0,
        0,
        0,
    ) + fn_bytes

    eocd = struct.pack(
        "<4s4H2IH",
        b"PK\x05\x06",
        0,
        0,
        1,
        1,
        len(cdfh),
        cd_offset,
        0,
    )
    path.write_bytes(lfh + enc_stream + cdfh + eocd)


class TestLinuxSparseAndTruncate:
    """Tests for Linux fallocate hole punching and ftruncate support."""

    def test_linux_fallocate_punch_hole_mocked(self, tmp_path: Path, monkeypatch) -> None:
        target = tmp_path / "linux_sparse.bin"
        target.write_bytes(b"\xAA" * (256 * 1024))

        mock_libc = MagicMock()
        mock_libc.fallocate.return_value = 0

        puncher = SparsePuncher(kernel32_dll=None, libc_cdll=mock_libc)
        # Force _k32 to None even when running on Windows
        puncher._k32 = None
        monkeypatch.setattr(sys, "platform", "linux")

        assert puncher.is_sparse_supported(target) is True
        assert puncher.mark_as_sparse(target) is True

        freed = puncher.punch_hole(target, offset=0, length=131072, cluster_size=65536)
        assert freed == 131072
        mock_libc.fallocate.assert_called_once()
        args = mock_libc.fallocate.call_args[0]
        assert args[1] == (FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE)
        assert args[2].value == 0
        assert args[3].value == 131072

    def test_linux_fallocate_error_raises_sparse_error(self, tmp_path: Path, monkeypatch) -> None:
        target = tmp_path / "linux_err.bin"
        target.write_bytes(b"\xAA" * (128 * 1024))

        mock_libc = MagicMock()
        mock_libc.fallocate.return_value = -1

        puncher = SparsePuncher(kernel32_dll=None, libc_cdll=mock_libc)
        puncher._k32 = None
        monkeypatch.setattr(sys, "platform", "linux")

        with pytest.raises(SparseError, match="fallocate"):
            puncher.punch_hole(target, offset=0, length=65536, cluster_size=65536)

    def test_truncator_fallback_raw_fd(self, tmp_path: Path) -> None:
        target = tmp_path / "fd_trunc.bin"
        target.write_bytes(b"X" * 1024)

        trunc = ReverseTruncator(kernel32_dll=None)
        trunc._k32 = None

        fd = os.open(target, os.O_RDWR)
        try:
            freed = trunc.truncate_tail(fd, 256)
            assert freed == 768
            assert os.fstat(fd).st_size == 256
        finally:
            os.close(fd)


class TestSevenZSparse:
    """Tests for 7z detection, -slt parsing, and sparse extraction."""

    def test_is_7z_file(self, tmp_path: Path) -> None:
        valid = tmp_path / "game.7z"
        valid.write_bytes(SEVENZ_SIGNATURE + b"\x00" * 26)
        invalid = tmp_path / "not7z.zip"
        invalid.write_bytes(b"PK\x03\x04" + b"\x00" * 20)

        assert is_7z_file(valid) is True
        assert is_7z_file(invalid) is False
        assert is_7z_file(tmp_path / "missing.7z") is False

    def test_parse_7z_slt_output_and_traversal_filter(self) -> None:
        sample = (
            "Listing archive: game.7z\n"
            "----------\n"
            "Path = data/level1.pak\n"
            "Size = 1048576\n"
            "Packed Size = 524288\n"
            "Attributes = A\n"
            "Encrypted = -\n"
            "Block = 0\n"
            "Offset = 0\n\n"
            "Path = ../evil.dll\n"
            "Size = 100\n"
            "Packed Size = 50\n"
            "Block = 1\n\n"
            "Path = data\n"
            "Folder = +\n"
            "Size = 0\n"
        )
        entries = parse_7z_slt_output(sample)
        assert len(entries) == 2
        assert entries[0].name == os.path.join("data", "level1.pak")
        assert entries[0].size == 1048576
        assert entries[0].packed_size == 524288
        assert entries[0].block_index == 0
        assert entries[0].is_dir is False
        assert entries[1].is_dir is True

    def test_sevenz_extract_retains_external_decoder_source(self, tmp_path: Path) -> None:
        arch = tmp_path / "repack.7z"
        arch.write_bytes(SEVENZ_SIGNATURE + b"\x00" * (256 * 1024))
        out_dir = tmp_path / "out"

        slt_out = (
            "----------\n"
            "Path = bin/game.exe\n"
            "Size = 1024\n"
            "Packed Size = 131072\n"
            "Attributes = A\n"
            "Encrypted = -\n"
            "Block = 0\n"
            "Offset = 0\n\n"
        )

        ext = SevenZSparseExtractor(arch, sevenz_bin="7z")
        ext.puncher = MagicMock()
        ext.puncher.punch_hole.return_value = 131072

        saved_events: list[int] = []

        mock_proc = MagicMock()
        mock_proc.__enter__.return_value = mock_proc
        mock_proc.stdout = io.BytesIO(b"x" * 1024)
        mock_proc.stderr = io.StringIO("")
        mock_proc.wait.return_value = 0

        with patch("subprocess.run", return_value=MagicMock(returncode=0, stdout=slt_out, stderr="")), \
             patch("subprocess.Popen", return_value=mock_proc):
            count = ext.extract(
                out_dir,
                password="secret",
                on_space_saved=saved_events.append,
            )

        assert count == 1
        ext.puncher.punch_hole.assert_not_called()
        assert saved_events == []
        assert arch.exists()
        assert (out_dir / "bin/game.exe").read_bytes() == b"x" * 1024


class TestPasswordSupport:
    """Tests for password-protected archive preflight and extraction."""

    def test_preflight_zipcrypto_password_check(self, tmp_path: Path) -> None:
        zp = tmp_path / "secret.zip"
        _build_zipcrypto_zip(zp, "readme.txt", b"Secret game key = 12345" * 10, "hunter2")

        shield = PreflightShield()
        ok_none, errs_none = shield.verify_archive(zp)
        assert ok_none is False
        assert any("encrypted" in e.lower() for e in errs_none)

        ok_bad, errs_bad = shield.verify_archive(zp, password="wrong")
        assert ok_bad is False
        assert any("password" in e.lower() for e in errs_bad)

        ok_good, errs_good = shield.verify_archive(zp, password="hunter2")
        assert ok_good is True
        assert errs_good == []

    def test_zip_reverse_extract_zipcrypto(self, tmp_path: Path) -> None:
        zp = tmp_path / "encrypted.zip"
        payload = b"Hello encrypted zeroextract payload!\n" * 20
        _build_zipcrypto_zip(zp, "data/config.ini", payload, "pw123")
        out_dir = tmp_path / "extracted"

        bad_ext = ZipReverseExtractor(zp, password="badpw")
        with pytest.raises(ZipFormatError, match="Incorrect password"):
            bad_ext.extract(output_dir=out_dir)
        assert zp.stat().st_size > 0  # Archive untouched on bad password

        good_ext = ZipReverseExtractor(zp, password="pw123")
        saved: list[int] = []
        paths = good_ext.extract(output_dir=out_dir, on_space_saved=saved.append)
        assert len(paths) == 1
        assert (out_dir / "data" / "config.ini").read_bytes() == payload
        assert zp.stat().st_size == 0
        assert sum(saved) > 0


class TestCliAndGuiPolish:
    """Tests for CLI help string, --password, cancel/resume, and GUI helpers."""

    def test_parser_help_mentions_rar_and_7z_and_password(self) -> None:
        parser = create_parser()
        help_text = parser.format_help()
        assert ".rar" in help_text
        assert ".7z" in help_text
        assert "--password" in help_text

    def test_cancel_preserves_journal_for_resume(self, tmp_path: Path) -> None:
        zp = tmp_path / "multi.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("a.txt", b"A" * 100)
            zf.writestr("b.txt", b"B" * 100)

        cancel_ev = threading.Event()
        cancel_ev.set()  # Cancel immediately before extracting first member

        ui = TerminalUI(stream=io.StringIO(), quiet=True)
        code = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=True,
            chunk_size=65536,
            min_headroom=0,
            ui=ui,
            cancel_event=cancel_ev,
        )
        assert code == 130
        from zeroextract.safety.journal import TransactionJournal
        sidecar_path = TransactionJournal.sidecar_path_for(zp)
        assert sidecar_path.exists()
        assert not (out_dir / ".unpack_journal.json").exists()

        # Resume without cancel_event completes cleanly
        code2 = main([str(zp), "-o", str(out_dir), "-q"])
        assert code2 == 0
        assert (out_dir / "a.txt").read_bytes() == b"A" * 100
        assert (out_dir / "b.txt").read_bytes() == b"B" * 100
        assert not sidecar_path.exists()

    def test_gui_helpers(self) -> None:
        assert _format_bytes_human(0) == "0 B"
        assert _format_bytes_human(1536) == "1.50 KB"
        assert _format_bytes_human(5 * 1024 * 1024) == "5.00 MB"
        assert _parse_drop_paths("{C:\\My Games\\repack.7z} D:\\other.zip") == [
            "C:\\My Games\\repack.7z",
            "D:\\other.zip",
        ]


class TestResumeAndRecovery:
    """Tests for sidecar journals, cancel messaging, deleted-output resume, and --recover."""

    def test_cancel_messaging_cli_and_gui(self, tmp_path: Path) -> None:
        from zeroextract.cli.gui import _build_pause_status_text
        from zeroextract.safety.journal import TransactionJournal

        zp = tmp_path / "game.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("a.txt", b"A" * 100)

        cancel_ev = threading.Event()
        cancel_ev.set()
        buf = io.StringIO()
        ui = TerminalUI(stream=buf, error_stream=buf, quiet=False)
        code = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=True,
            chunk_size=65536,
            min_headroom=0,
            ui=ui,
            cancel_event=cancel_ev,
        )
        assert code == 130
        out_text = buf.getvalue()
        sidecar = TransactionJournal.sidecar_path_for(zp)
        assert "modified in-place" in out_text
        assert str(sidecar) in out_text

        gui_msg = _build_pause_status_text(str(zp))
        assert "modified in-place" in gui_msg
        assert sidecar.name in gui_msg

    def test_resume_after_output_dir_deleted(self, tmp_path: Path) -> None:
        import shutil
        from zeroextract.formats.zip_reverse import ZipReverseExtractor
        from zeroextract.safety.journal import TransactionJournal

        zp = tmp_path / "partial.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("first.txt", b"1" * 200)
            zf.writestr("second.txt", b"2" * 200)
            zf.writestr("third.txt", b"3" * 200)

        # Simulate partial extraction: extract only the tail entry ('third.txt'),
        # truncate the archive, and record it in the sidecar journal.
        ext = ZipReverseExtractor(str(zp))
        entries = ext.scan_central_directory()
        sidecar = TransactionJournal.sidecar_path_for(zp)
        journal = TransactionJournal(zp, journal_path=str(sidecar))
        journal.load_or_create()
        journal.set_planned_entries([
            {
                "filename": e.filename,
                "compression_method": e.compression_method,
                "compressed_size": e.compressed_size,
                "uncompressed_size": e.uncompressed_size,
                "crc32": e.crc32,
                "local_header_offset": e.local_header_offset,
                "is_dir": e.is_dir,
                "flag_bits": e.flag_bits,
                "mod_time": e.mod_time,
                "mod_date": e.mod_date,
                "external_attr": e.external_attr,
            }
            for e in entries
        ])

        # Extract tail entry ('third.txt') and truncate archive up to its offset
        tail_entry = entries[0]
        ext.extract_entry(tail_entry, out_dir)
        with open(zp, "r+b") as f:
            f.truncate(tail_entry.local_header_offset)
        journal.mark_completed(tail_entry.filename, tail_entry.uncompressed_size, tail_entry.crc32, flush=True)
        journal.close(success=False)

        # User deletes the partial output directory while 'third.txt' was already truncated from archive (R2)
        shutil.rmtree(out_dir)
        assert sidecar.exists()
        truncated_bytes = zp.read_bytes()
        sidecar_bytes = sidecar.read_bytes()

        # Normal resume MUST fail safely without mutating remaining archive or retiring journal
        buf = io.StringIO()
        ui = TerminalUI(stream=buf, error_stream=buf, quiet=False)
        code = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=False,
            chunk_size=65536,
            min_headroom=0,
            ui=ui,
        )
        assert code == 1
        assert "missing or modified" in buf.getvalue()
        assert zp.read_bytes() == truncated_bytes
        assert sidecar.read_bytes() == sidecar_bytes

        # Restoring the verified completed file allows resume to complete cleanly
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "third.txt").write_bytes(b"3" * 200)
        code2 = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=False,
            chunk_size=65536,
            min_headroom=0,
            ui=TerminalUI(stream=io.StringIO(), quiet=True),
        )
        assert code2 == 0
        assert (out_dir / "third.txt").read_bytes() == b"3" * 200
        assert (out_dir / "second.txt").read_bytes() == b"2" * 200
        assert (out_dir / "first.txt").read_bytes() == b"1" * 200
        assert zp.stat().st_size == 0
        assert not sidecar.exists()

    def test_legacy_in_output_journal_resume(self, tmp_path: Path) -> None:
        from zeroextract.formats.zip_reverse import ZipReverseExtractor
        from zeroextract.safety.journal import TransactionJournal

        zp = tmp_path / "legacy.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("a.txt", b"A" * 100)
            zf.writestr("b.txt", b"B" * 100)

        ext = ZipReverseExtractor(str(zp))
        entries = ext.scan_central_directory()
        legacy_j = out_dir / TransactionJournal.DEFAULT_JOURNAL_FILENAME
        journal = TransactionJournal(zp, journal_path=str(legacy_j))
        journal.load_or_create()
        journal.set_planned_entries([
            {
                "filename": e.filename,
                "compression_method": e.compression_method,
                "compressed_size": e.compressed_size,
                "uncompressed_size": e.uncompressed_size,
                "crc32": e.crc32,
                "local_header_offset": e.local_header_offset,
                "is_dir": e.is_dir,
                "flag_bits": e.flag_bits,
                "mod_time": e.mod_time,
                "mod_date": e.mod_date,
                "external_attr": e.external_attr,
            }
            for e in entries
        ])
        tail_entry = entries[0]
        ext.extract_entry(tail_entry, out_dir)
        with open(zp, "r+b") as f:
            f.truncate(tail_entry.local_header_offset)
        journal.mark_completed(tail_entry.filename, tail_entry.uncompressed_size, tail_entry.crc32, flush=True)
        journal.close(success=False)

        assert legacy_j.exists()
        assert main([str(zp), "-o", str(out_dir), "-q"]) == 0
        assert (out_dir / "a.txt").read_bytes() == b"A" * 100
        assert (out_dir / "b.txt").read_bytes() == b"B" * 100
        assert not legacy_j.exists()

    def test_recover_eocdless_zip_and_reject_unsafe_layouts(self, tmp_path: Path) -> None:
        import struct
        from zeroextract.formats.zip_reverse import ZipReverseExtractor

        # 1. Valid EOCD-less ZIP (truncated cleanly at tail entry boundary)
        zp = tmp_path / "eocdless.zip"
        with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("one.txt", b"hello " * 50)
            zf.writestr("two.txt", b"world " * 50)
            zf.writestr("three.txt", b"tail " * 50)

        entries = ZipReverseExtractor(str(zp)).scan_central_directory()
        with open(zp, "r+b") as f:
            f.truncate(entries[0].local_header_offset)
        orig_bytes = zp.read_bytes()

        # Without --recover, must fail and leave archive untouched
        out_dir = tmp_path / "out_rec"
        buf = io.StringIO()
        code_no_rec = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=False,
            chunk_size=65536,
            min_headroom=0,
            ui=TerminalUI(stream=buf, error_stream=buf, quiet=False),
            recover=False,
        )
        assert code_no_rec == 1
        assert "--recover" in buf.getvalue()
        assert zp.read_bytes() == orig_bytes

        # With --recover, succeeds and truncates to 0 bytes
        code_rec = main([str(zp), "-o", str(out_dir), "--recover", "-q"])
        assert code_rec == 0
        assert (out_dir / "one.txt").read_bytes() == b"hello " * 50
        assert (out_dir / "two.txt").read_bytes() == b"world " * 50
        assert zp.stat().st_size == 0

        # 2. Random non-ZIP file must fail --recover without modification
        rand_p = tmp_path / "random.zip"
        rand_data = b"NOT_A_ZIP_HEADER_AT_ALL_" * 10
        rand_p.write_bytes(rand_data)
        assert main([str(rand_p), "-o", str(tmp_path / "out_rand"), "--recover", "-q"]) == 1
        assert rand_p.read_bytes() == rand_data

        # 3. Mid-entry truncated LFH must fail --recover without modification
        trunc_p = tmp_path / "mid_trunc.zip"
        trunc_p.write_bytes(orig_bytes[:-10])
        assert main([str(trunc_p), "-o", str(tmp_path / "out_trunc"), "--recover", "-q"]) == 1
        assert trunc_p.read_bytes() == orig_bytes[:-10]

        # 4. Data-descriptor (flag bit 3) LFH must be rejected without modification
        dd_p = tmp_path / "data_desc.zip"
        dd_lfh = struct.pack("<4s5H3I2H", b"PK\x03\x04", 20, 0x08, 0, 0, 0, 0, 0, 0, 5, 0) + b"a.txt" + b"hello"
        dd_p.write_bytes(dd_lfh)
        assert main([str(dd_p), "-o", str(tmp_path / "out_dd"), "--recover", "-q"]) == 1
        assert dd_p.read_bytes() == dd_lfh

        # 5. Unsupported compression method must be rejected without modification
        unsup_p = tmp_path / "unsup.zip"
        unsup_lfh = struct.pack("<4s5H3I2H", b"PK\x03\x04", 20, 0, 9, 0, 0, 0, 5, 5, 5, 0) + b"a.txt" + b"hello"
        unsup_p.write_bytes(unsup_lfh)
        assert main([str(unsup_p), "-o", str(tmp_path / "out_unsup"), "--recover", "-q"]) == 1
        assert unsup_p.read_bytes() == unsup_lfh

    def test_zip_resume_rejects_same_size_corrupted_output_before_mutation(self, tmp_path: Path) -> None:
        """Completed output with matching size but wrong CRC must abort resume before truncation (R2, R3)."""
        from zeroextract.safety.journal import TransactionJournal

        zp = tmp_path / "corrupt_out.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("head.txt", b"HEAD_DATA_" * 20)
            zf.writestr("tail.txt", b"TAIL_DATA_" * 20)

        ext = ZipReverseExtractor(str(zp))
        entries = ext.scan_central_directory()
        sidecar = TransactionJournal.sidecar_path_for(zp)
        journal = TransactionJournal(zp, journal_path=str(sidecar))
        journal.load_or_create()
        journal.set_planned_entries([
            {
                "filename": e.filename,
                "compression_method": e.compression_method,
                "compressed_size": e.compressed_size,
                "uncompressed_size": e.uncompressed_size,
                "crc32": e.crc32,
                "local_header_offset": e.local_header_offset,
                "is_dir": e.is_dir,
                "flag_bits": e.flag_bits,
                "mod_time": e.mod_time,
                "mod_date": e.mod_date,
                "external_attr": e.external_attr,
            }
            for e in entries
        ])

        tail_entry = entries[0]
        ext.extract_entry(tail_entry, out_dir)
        with open(zp, "r+b") as f:
            f.truncate(tail_entry.local_header_offset)
        journal.mark_completed(
            tail_entry.filename,
            tail_entry.uncompressed_size,
            tail_entry.crc32,
            flush=True,
            record_id=TransactionJournal.entry_record_id(tail_entry.filename, tail_entry.local_header_offset),
            local_header_offset=tail_entry.local_header_offset,
        )
        journal.close(success=False)

        # Replace tail output with exact same length but wrong bytes
        wrong_bytes = b"X" * tail_entry.uncompressed_size
        (out_dir / "tail.txt").write_bytes(wrong_bytes)
        arch_snapshot = zp.read_bytes()

        assert main([str(zp), "-o", str(out_dir), "-q"]) == 1
        assert zp.read_bytes() == arch_snapshot
        assert sidecar.exists()
        assert not (out_dir / "head.txt").exists()

    def test_malformed_journal_error_cli_and_gui_consistency(self, tmp_path: Path) -> None:
        """Malformed or incompatible journal fails cleanly without overwriting disk state (Q2)."""
        from zeroextract.cli.gui import _friendly_error_message
        from zeroextract.safety.exceptions import JournalError
        from zeroextract.safety.journal import TransactionJournal

        zp = tmp_path / "broken_j.zip"
        out_dir = tmp_path / "out"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("a.txt", b"hello")
        orig_arch = zp.read_bytes()

        sidecar = TransactionJournal.sidecar_path_for(zp)
        raw_bad = "{not valid json"
        sidecar.write_text(raw_bad, encoding="utf-8")

        buf = io.StringIO()
        code = extract_single_archive(
            archive_path_str=str(zp),
            output_dir_str=str(out_dir),
            dry_run=False,
            no_verify=False,
            chunk_size=65536,
            min_headroom=0,
            ui=TerminalUI(stream=buf, error_stream=buf, quiet=False),
        )
        assert code == 1
        assert zp.read_bytes() == orig_arch
        assert sidecar.read_text(encoding="utf-8") == raw_bad
        err_msg = buf.getvalue()
        assert "journal" in err_msg.lower()
        assert "progress file" in _friendly_error_message(err_msg).lower()

        # Ambiguous legacy name-only entry must raise JournalError
        with pytest.raises(JournalError, match="Ambiguous"):
            TransactionJournal.resolve_completed_entries(
                {"dup.txt": {}},
                [
                    {"filename": "dup.txt", "local_header_offset": 0},
                    {"filename": "dup.txt", "local_header_offset": 100},
                ],
            )

    def test_external_7z_and_rar_interruption_and_verified_resume(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """External 7z and RAR support verified skipping on restart while retaining sources (R4)."""
        from zeroextract.formats.rar_sparse import RarFileEntry, RarSparseExtractor
        from zeroextract.safety.journal import TransactionJournal

        # 1. External 7z interruption & restart
        sz_arch = tmp_path / "game.7z"
        sz_arch.write_bytes(SEVENZ_SIGNATURE + b"\x00" * 64)
        sz_orig = sz_arch.read_bytes()
        sz_out = tmp_path / "out_7z"

        slt_out = (
            "----------\n"
            "Path = first.bin\n"
            "Size = 5\n"
            "Packed Size = 5\n"
            "Attributes = A\n"
            "Block = 0\n"
            "Offset = 0\n\n"
            "Path = second.bin\n"
            "Size = 6\n"
            "Packed Size = 6\n"
            "Attributes = A\n"
            "Block = 0\n"
            "Offset = 5\n\n"
        )
        payloads_7z = {"first.bin": b"12345", "second.bin": b"ABCDEF"}
        extracted_calls_7z: list[str] = []
        cancel_after_first = threading.Event()

        def fake_7z_extract(cmd, target: Path, size: int, cancel) -> int:
            member_name = cmd[-1]
            extracted_calls_7z.append(member_name)
            data = payloads_7z[member_name]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if member_name == "first.bin":
                cancel_after_first.set()
            return zlib.crc32(data) & 0xFFFFFFFF

        with (
            patch.object(SevenZSparseExtractor, "_find_7z", return_value="7z"),
            patch("zeroextract.formats.sevenz_sparse.subprocess.run", return_value=MagicMock(returncode=0, stdout=slt_out, stderr="")),
            patch("zeroextract.formats.sevenz_sparse.extract_to_file", side_effect=fake_7z_extract),
        ):
            code1 = extract_single_archive(
                archive_path_str=str(sz_arch),
                output_dir_str=str(sz_out),
                dry_run=False,
                no_verify=True,
                chunk_size=65536,
                min_headroom=0,
                ui=TerminalUI(stream=io.StringIO(), quiet=True),
                cancel_event=cancel_after_first,
            )
            assert code1 == 130
            assert extracted_calls_7z == ["first.bin"]
            sz_journal = TransactionJournal.sidecar_path_for(sz_arch)
            assert sz_journal.exists()

            # Restart must verify & skip first.bin and extract only second.bin
            extracted_calls_7z.clear()
            code2 = extract_single_archive(
                archive_path_str=str(sz_arch),
                output_dir_str=str(sz_out),
                dry_run=False,
                no_verify=True,
                chunk_size=65536,
                min_headroom=0,
                ui=TerminalUI(stream=io.StringIO(), quiet=True),
            )
            assert code2 == 0
            assert extracted_calls_7z == ["second.bin"]
            assert (sz_out / "first.bin").read_bytes() == b"12345"
            assert (sz_out / "second.bin").read_bytes() == b"ABCDEF"
            assert sz_arch.read_bytes() == sz_orig
            assert not sz_journal.exists()

        # 2. External RAR interruption & restart (including tampered output rejection)
        rar_arch = tmp_path / "game_rar5.rar"
        rar_arch.write_bytes(b"Rar!\x1a\x07\x01\x00" + b"\x00" * 64)
        rar_orig = rar_arch.read_bytes()
        rar_out = tmp_path / "out_rar"
        rar_entries = [
            RarFileEntry("alpha.bin", 8, 4, 4, False),
            RarFileEntry("beta.bin", 12, 5, 5, False),
        ]
        payloads_rar = {"alpha.bin": b"ALPH", "beta.bin": b"BETAA"}
        extracted_calls_rar: list[str] = []
        cancel_rar = threading.Event()

        def fake_rar_extract(cmd, target: Path, size: int, cancel) -> int:
            member_name = cmd[-1]
            extracted_calls_rar.append(member_name)
            data = payloads_rar[member_name]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if member_name == "alpha.bin":
                cancel_rar.set()
            return zlib.crc32(data) & 0xFFFFFFFF

        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch.object(RarSparseExtractor, "get_entries", return_value=rar_entries),
            patch("zeroextract.formats.rar_sparse.extract_to_file", side_effect=fake_rar_extract),
        ):
            code_r1 = extract_single_archive(
                archive_path_str=str(rar_arch),
                output_dir_str=str(rar_out),
                dry_run=False,
                no_verify=True,
                chunk_size=65536,
                min_headroom=0,
                ui=TerminalUI(stream=io.StringIO(), quiet=True),
                cancel_event=cancel_rar,
            )
            assert code_r1 == 130
            assert extracted_calls_rar == ["alpha.bin"]

            # Corrupt alpha.bin on disk before restart -> must fail preflight before extracting beta.bin
            (rar_out / "alpha.bin").write_bytes(b"XXXX")
            extracted_calls_rar.clear()
            assert main([str(rar_arch), "-o", str(rar_out), "--no-verify", "-q"]) == 1
            assert extracted_calls_rar == []

            # Restore alpha.bin -> resume skips alpha.bin and extracts only beta.bin
            (rar_out / "alpha.bin").write_bytes(b"ALPH")
            assert main([str(rar_arch), "-o", str(rar_out), "--no-verify", "-q"]) == 0
            assert extracted_calls_rar == ["beta.bin"]
            assert (rar_out / "alpha.bin").read_bytes() == b"ALPH"
            assert (rar_out / "beta.bin").read_bytes() == b"BETAA"
            assert rar_arch.read_bytes() == rar_orig


def _make_fake_tk_modules(scheduled_callbacks: list):
    """Build minimal portable tk/ttk/messagebox shims so launch_gui runs headlessly."""
    import types

    class _FakeVar:
        def __init__(self, value=None):
            self._val = value

        def get(self):
            return self._val

        def set(self, v) -> None:
            self._val = v

        def trace_add(self, *_a, **_k) -> None:
            pass

    class _FakeWidget:
        def __init__(self, *args, **kwargs):
            pass

        def pack(self, *args, **kwargs):
            return self

        def pack_forget(self, *args, **kwargs):
            return self

        def configure(self, *args, **kwargs):
            pass

        def bind(self, *args, **kwargs):
            pass

        def delete(self, *args, **kwargs):
            pass

        def get_children(self):
            return ()

        def insert(self, *args, **kwargs):
            return "item0"

        def heading(self, *args, **kwargs):
            pass

        def column(self, *args, **kwargs):
            pass

        def yview(self, *args, **kwargs):
            pass

        def see(self, *args, **kwargs):
            pass

        def add_command(self, *args, **kwargs):
            pass

        def add_checkbutton(self, *args, **kwargs):
            pass

        def add_separator(self, *args, **kwargs):
            pass

        def add_cascade(self, *args, **kwargs):
            pass

        def selection(self):
            return ()

        def focus_set(self):
            pass

        def destroy(self):
            pass

        def transient(self, *args, **kwargs):
            pass

        def grab_set(self):
            pass

        def protocol(self, *args, **kwargs):
            pass

        def resizable(self, *args, **kwargs):
            pass

        def __getattr__(self, _name):
            return lambda *args, **kwargs: None

    class _FakeRoot(_FakeWidget):
        def __init__(self):
            super().__init__()
            self._alive = True

        def title(self, *_a):
            pass

        def geometry(self, *_a):
            pass

        def minsize(self, *_a):
            pass

        def iconbitmap(self, *_a):
            pass

        def config(self, **_k):
            pass

        def deiconify(self):
            pass

        def lift(self):
            pass

        def after(self, ms, func=None, *args):
            if func is not None and self._alive:
                scheduled_callbacks.append((ms, func, args))
            return "after0"

        def mainloop(self):
            import time

            deadline = time.monotonic() + 5.0
            while self._alive and time.monotonic() < deadline:
                if scheduled_callbacks:
                    ms, fn, args = scheduled_callbacks.pop(0)
                    if ms >= 100 and fn.__name__ in ("check_log_queue", "poll_explorer"):
                        # Pump worker completions briefly without spinning forever
                        time.sleep(0.02)
                    fn(*args)
                else:
                    time.sleep(0.01)

    class _FakeStyle:
        def theme_use(self, *_a):
            pass

        def configure(self, *_a, **_k):
            pass

        def map(self, *_a, **_k):
            pass

    fake_tk = types.SimpleNamespace(
        Tk=_FakeRoot,
        StringVar=lambda value="": _FakeVar(value),
        BooleanVar=lambda value=False: _FakeVar(value),
        Menu=_FakeWidget,
        Text=_FakeWidget,
        Toplevel=_FakeWidget,
        END="end",
        BOTH="both",
        X="x",
        Y="y",
        LEFT="left",
        RIGHT="right",
        BOTTOM="bottom",
        NORMAL="normal",
        DISABLED="disabled",
    )
    fake_ttk = types.SimpleNamespace(
        Style=_FakeStyle,
        Frame=_FakeWidget,
        Label=_FakeWidget,
        Button=_FakeWidget,
        Entry=_FakeWidget,
        Checkbutton=_FakeWidget,
        Separator=_FakeWidget,
        Treeview=_FakeWidget,
        Scrollbar=_FakeWidget,
        Progressbar=_FakeWidget,
        LabelFrame=_FakeWidget,
    )
    fake_msg = types.SimpleNamespace(
        showinfo=lambda *a, **k: None,
        showwarning=lambda *a, **k: None,
        showerror=lambda *a, **k: None,
    )
    return fake_tk, fake_ttk, fake_msg


class TestExtractHerePreflightAndExplorer:
    """Tests for Extract Here parity, GUI/CLI preflight parity, and 21-launch Explorer deduplication."""

    def test_cli_extract_here_single_zip_multipart_zip_and_rar4_store(self, tmp_path: Path) -> None:
        from tests.fixtures.archive_builder import create_multi_part_zip
        from tests.unit.test_store_recovery import make_set

        # 1. Single ZIP --extract-here -> extracts into archive.parent
        d1 = tmp_path / "single"
        d1.mkdir()
        zp = d1 / "bundle.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("here_file.txt", b"extract here zip")
        assert main([str(zp), "--extract-here", "--min-headroom", "0", "-q"]) == 0
        assert (d1 / "here_file.txt").read_bytes() == b"extract here zip"
        assert not (d1 / "bundle").exists()
        assert zp.stat().st_size == 0

        # 2. Multipart ZIP --extract-here -> extracts into archive.parent
        d2 = tmp_path / "mzip"
        d2.mkdir()
        m_payload = os.urandom(60 * 1024)
        zvols = create_multi_part_zip(
            d2 / "mpack.zip",
            {"nested/mdata.bin": m_payload},
            max_volume_size=20 * 1024,
            compression=zipfile.ZIP_STORED,
        )
        assert len(zvols) >= 3
        assert main([str(zvols[0]), "--extract-here", "--min-headroom", "0", "-q"]) == 0
        assert (d2 / "nested" / "mdata.bin").read_bytes() == m_payload
        assert not (d2 / "mpack").exists()
        assert not any(v.exists() for v in zvols)

        # 3. Multipart RAR4 Store --extract-here -> extracts into archive.parent
        d3 = tmp_path / "mrar"
        d3.mkdir()
        r_payload = os.urandom(256 * 1024)
        rvols = make_set(d3, r_payload, parts=2, stem="rpack", member_name="sub/rdata.bin")
        assert main([str(rvols[0]), "--extract-here", "--min-headroom", "0", "-q"]) == 0
        assert (d3 / "sub" / "rdata.bin").read_bytes() == r_payload
        assert not (d3 / "rpack").exists()
        assert not any(v.exists() for v in rvols)

    def test_gui_cli_and_dry_run_preflight_parity(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from zeroextract.cli.gui import run_gui_preflight
        from zeroextract.fs.headroom import HeadroomMonitor
        from zeroextract.safety.preverify import run_preflight

        zp = tmp_path / "parity.zip"
        payload = b"PARITY_DATA_" * 5000
        with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("game.bin", payload)
        orig_bytes = zp.read_bytes()

        # Freeze headroom readings so parity comparison cannot drift between calls (T2)
        monkeypatch.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 256 * 1024 * 1024)

        # Valid archive parity
        cli_rep = run_preflight(zp)
        gui_rep = run_gui_preflight(str(zp))
        assert cli_rep.to_dict() == gui_rep.to_dict()

        buf = io.StringIO()
        code = main([str(zp), "--dry-run"])
        assert code == 0
        with patch("sys.stdout", buf):
            code2 = main([str(zp), "--dry-run"])
        assert code2 == 0
        out_txt = buf.getvalue()
        assert f"Strategy: {cli_rep.strategy}" in out_txt
        assert "Required:" in out_txt
        assert "Available:" in out_txt
        assert "within budget" in out_txt
        assert zp.read_bytes() == orig_bytes

        # Collision parity vs Test button (check_output_collisions=False)
        existing_out = tmp_path / "parity"
        existing_out.mkdir()
        (existing_out / "game.bin").write_bytes(b"already here")
        assert run_preflight(zp, output_dir=existing_out, check_output_collisions=True).ok is False
        assert run_gui_preflight(str(zp), output_dir=str(existing_out), check_output_collisions=False).ok is True

        # Over-budget parity between CLI --dry-run, run_preflight, and run_gui_preflight
        monkeypatch.setattr(HeadroomMonitor, "get_free_space", lambda self, p: 1024)
        over_cli = run_preflight(zp, output_dir=tmp_path / "fresh_out")
        over_gui = run_gui_preflight(str(zp), output_dir=str(tmp_path / "fresh_out"))
        assert over_cli.ok is False and over_gui.ok is False
        assert over_cli.first_over_budget == over_gui.first_over_budget
        assert over_cli.first_over_budget is not None
        err_buf = io.StringIO()
        with patch("sys.stdout", err_buf):
            assert main([str(zp), "-o", str(tmp_path / "fresh_out"), "--dry-run"]) == 1
        assert "First budget-exceeding point:" in err_buf.getvalue()
        assert zp.read_bytes() == orig_bytes

    @pytest.mark.parametrize("action", ["here", "test"])
    def test_gui_poll_explorer_coalesces_21_parts(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        action: str,
    ) -> None:
        import importlib
        import queue
        import time
        import zeroextract.cli.gui as gui_mod
        from tests.fixtures.archive_builder import create_multi_part_zip

        if not gui_mod.HAS_PYSIDE6:
            pytest.skip("PySide6 not installed in this environment")

        monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
        cli_main_mod = importlib.import_module("zeroextract.cli.main")
        vols = create_multi_part_zip(
            tmp_path / "burst21.zip",
            {"item.bin": os.urandom(42 * 1024)},
            max_volume_size=2048,
            split_format="pkware",
            compression=zipfile.ZIP_STORED,
        )
        assert len(vols) >= 21

        if action == "test":
            originals = {part: part.read_bytes() for part in vols}
        calls = []
        real_extract = cli_main_mod.extract_single_archive

        def record_extraction(**kwargs):
            calls.append(kwargs)
            return real_extract(**kwargs) if kwargs["dry_run"] else 0

        monkeypatch.setattr(cli_main_mod, "extract_single_archive", record_extraction)

        q: queue.Queue = queue.Queue()
        for vp in vols[:21]:
            q.put([action, [str(vp)]])

        app = gui_mod.QApplication.instance() or gui_mod.QApplication([])
        settings = gui_mod.QtCore.QSettings(str(tmp_path / "settings.ini"), gui_mod.QtCore.QSettings.IniFormat)
        settings.setValue("confirmed_in_place", True)
        monkeypatch.setattr(gui_mod.QtCore, "QSettings", lambda *_: settings)
        reviews = []
        original_exec = gui_mod.QMessageBox.exec

        def confirm_review(dialog):
            reviews.append(dialog.text())
            gui_mod.QTimer.singleShot(0, next(
                button.click for button in dialog.buttons()
                if dialog.buttonRole(button) == gui_mod.QMessageBox.AcceptRole
            ))
            return original_exec(dialog)

        monkeypatch.setattr(gui_mod.QMessageBox, "exec", confirm_review)
        win = gui_mod.ZeroExtractWindow(explorer_queue=q)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and (len(calls) < 1 or win.is_extracting):
            app.processEvents()
            time.sleep(0.02)
        win.close()
        app.processEvents()

        assert len(calls) == 1
        assert calls[0]["dry_run"] == (action == "test")
        if action == "test":
            assert not reviews
            assert win.outcome_title.text() == "No files changed"
            assert all(part.read_bytes() == data for part, data in originals.items())
            assert not (tmp_path / "burst21").exists()
        else:
            assert calls[0]["output_dir_str"] is None
            assert calls[0]["extract_here"] is True
            assert reviews == ["Extract into an existing folder?"]

    def test_run_zeroextract_dispatch_and_21_concurrent_explorer_launches(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import run_zeroextract
        from tests.fixtures.archive_builder import create_multi_part_zip
        from zeroextract.cli import explorer, gui as gui_mod
        from zeroextract.formats.multi_volume import deduplicate_archive_inputs

        # Guard missing / invalid --explorer args cleanly
        assert run_zeroextract.dispatch(["--explorer"]) == 2
        assert run_zeroextract.dispatch(["--explorer", "here"]) == 2
        assert run_zeroextract.dispatch(["--explorer", "invalid_action", "a.zip"]) == 2
        assert run_zeroextract.dispatch([]) == 2

        # Redirect runtime state/keys to tmp_path so user profile is untouched
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
        monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / ("runtime-" + "x" * 112)))
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg_state"))
        monkeypatch.setenv("HOME", str(tmp_path / "home"))

        work = tmp_path / "work"
        work.mkdir()
        payload = os.urandom(42 * 1024)
        vols = create_multi_part_zip(
            work / "multi21.zip",
            {"extracted_payload.bin": payload},
            max_volume_size=2048,
            split_format="pkware",
            compression=zipfile.ZIP_STORED,
        )
        assert len(vols) >= 21
        parts_21 = vols[:21]

        gui_calls: list[int] = []
        extract_calls: list[str] = []

        def fake_launch_gui(explorer_queue=None, **_kwargs):
            import time

            gui_calls.append(1)
            seen_keys: set[tuple[str, str, str]] = set()
            collected: list[tuple[str, str]] = []
            deadline = time.monotonic() + 2.0
            last_item = time.monotonic()
            while time.monotonic() < deadline:
                drained = False
                while explorer_queue is not None and not explorer_queue.empty():
                    action, paths = explorer_queue.get_nowait()
                    for p in deduplicate_archive_inputs(paths):
                        k = gui_mod._explorer_set_key(action, p)
                        if k not in seen_keys:
                            seen_keys.add(k)
                            collected.append((action, p))
                    drained = True
                    last_item = time.monotonic()
                if len(seen_keys) >= 1 and (time.monotonic() - last_item) >= 0.25:
                    break
                if not drained:
                    time.sleep(0.02)

            for action, p in collected:
                extract_calls.append(p)
                assert action == "here"
                assert main([p, "--extract-here", "--min-headroom", "0", "-q"]) == 0
            return 0

        monkeypatch.setattr(gui_mod, "launch_gui", fake_launch_gui)

        barrier = threading.Barrier(21)
        results: list[int] = []
        errors: list[BaseException] = []
        res_lock = threading.Lock()

        def _worker(part_path: Path) -> None:
            try:
                barrier.wait(timeout=10)
                rc = explorer.launch("here", [str(part_path)])
                with res_lock:
                    results.append(rc)
            except BaseException as exc:
                with res_lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_worker, args=(vp,)) for vp in parts_21]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)

        assert not errors, f"Explorer launch errors: {errors}"
        assert results == [0] * 21
        assert len(gui_calls) == 1
        assert len(extract_calls) == 1
        assert (work / "extracted_payload.bin").read_bytes() == payload
        assert not (work / "multi21").exists()

    def test_gui_pause_status_text_matches_archive_strategy(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Pause guidance names strategy-specific journals and distinguishes retained sources (U2)."""
        from zeroextract.cli.gui import _build_pause_status_text
        from zeroextract.formats.rar_sparse import RAR5_SIGNATURE, RarSparseExtractor
        from zeroextract.formats.sevenz_sparse import SEVENZ_SIGNATURE, SevenZSparseExtractor
        from tests.fixtures.archive_builder import create_multi_part_zip, create_simple_zip
        from tests.unit.test_store_recovery import make_set

        def _no_decoder(_self):
            raise RuntimeError("External decoder unavailable")

        monkeypatch.setattr(RarSparseExtractor, "_find_unrar", _no_decoder)
        monkeypatch.setattr(SevenZSparseExtractor, "_find_7z", _no_decoder)

        # 1. Single ZIP -> archive-side .zeroextract-journal.json + in-place warning
        sz = tmp_path / "single.zip"
        create_simple_zip(sz, {"a.txt": b"hello"})
        single_msg = _build_pause_status_text(str(sz), str(tmp_path / "single"))
        assert ".single.zip.zeroextract-journal.json" in single_msg
        assert "modified in-place" in single_msg

        # 2. Multipart ZIP -> .zip-multi-journal.json
        mz = create_multi_part_zip(
            tmp_path / "multi_zip.zip",
            {"b.bin": b"Z" * (48 * 1024)},
            max_volume_size=16 * 1024,
            compression=zipfile.ZIP_STORED,
        )
        mzip_msg = _build_pause_status_text(str(mz[0]), str(tmp_path / "multi_zip"))
        assert ".multi_zip.zip-multi-journal.json" in mzip_msg

        # 3. Multipart RAR4 Store -> .rar-store-journal.json (without external unrar)
        rdir = tmp_path / "rar4"
        rdir.mkdir()
        rvols = make_set(rdir, b"R" * (64 * 1024), parts=2, stem="storepack")
        rstore_msg = _build_pause_status_text(str(rvols[0]), str(rdir / "storepack"))
        assert ".storepack.rar-store-journal.json" in rstore_msg

        # 4. Retained-source RAR5 & 7z -> keep source intact and name archive-side journal
        rar5 = tmp_path / "comp.rar"
        rar5.write_bytes(RAR5_SIGNATURE + b"\x00" * 64)
        rar5_msg = _build_pause_status_text(str(rar5), str(tmp_path / "comp"))
        assert ".comp.rar.zeroextract-journal.json" in rar5_msg
        assert "kept intact" in rar5_msg

        sz7 = tmp_path / "comp.7z"
        sz7.write_bytes(SEVENZ_SIGNATURE + b"\x00" * 64)
        sz7_msg = _build_pause_status_text(str(sz7), str(tmp_path / "comp7z"))
        assert ".comp.7z.zeroextract-journal.json" in sz7_msg
        assert "kept intact" in sz7_msg

        # 5. Missing/empty path -> format-neutral guidance
        neutral = _build_pause_status_text("")
        assert ".zeroextract-journal.json" not in neutral
        assert "progress journal file" in neutral
