"""Unit tests for multi-volume RAR extraction and CLI integration."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
import zipfile
import zlib

from tests.fixtures.archive_builder import create_multi_part_zip
from zeroextract.cli.gui import _inspect_archive_entries
from zeroextract.cli.main import main
from zeroextract.formats import rar_store
from zeroextract.formats.multi_volume import (
    MultiVolumeStreamer,
    deduplicate_archive_inputs,
    default_output_dir,
    zip_journal_sidecar,
)
from zeroextract.formats.rar_sparse import RAR4_SIGNATURE, RAR5_SIGNATURE, RarSparseExtractor
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.preverify import run_preflight


SAMPLE_UNRAR_LT_OUTPUT = """\
        Name: game_folder
        Type: Directory
        Size: 0
        Packed size: 0

        Name: game_folder/setup.exe
        Type: File
        Size: 2048
        Packed size: 1024

        Name: game_folder/data.bin
        Type: File
        Size: 1024
        Packed size: 512

        Name: ../evil.txt
        Type: File
        Size: 999
        Packed size: 500
"""


class TestRarMultiVolume(unittest.TestCase):
    """Tests for multi-volume RAR parsing, extraction, and cleanup."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.volumes = []
        for idx in (1, 2, 3):
            vol = self.dir / f"game.part0{idx}.rar"
            vol.write_bytes(RAR5_SIGNATURE + b"\x00" * 128)
            self.volumes.append(vol)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_unrar_lt_parses_entries_and_filters_traversal(self) -> None:
        with patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"):
            ext = RarSparseExtractor(self.volumes[0], volumes=self.volumes)
            ext._unrar_bin = "unrar"

        with patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT):
            entries = ext.get_entries()

        self.assertTrue(ext.is_multi_volume)
        self.assertEqual(len(entries), 3)
        self.assertTrue(entries[0].is_dir)
        self.assertEqual(entries[1].unpacked_size, 2048)
        self.assertEqual(entries[2].unpacked_size, 1024)
        self.assertFalse(any("evil.txt" in e.name for e in entries))

    def test_get_entries_falls_back_to_vb_when_lt_fails(self) -> None:
        with patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"):
            ext = RarSparseExtractor(self.volumes[0], volumes=self.volumes)
            ext._unrar_bin = "unrar"

        def fake_check_output(cmd, **kwargs):
            if cmd[1] == "lt":
                raise subprocess.CalledProcessError(1, cmd)
            return "setup.exe\ndata.bin\n"

        with patch("zeroextract.formats.rar_sparse.subprocess.check_output", side_effect=fake_check_output):
            entries = ext.get_entries()

        self.assertEqual([e.name for e in entries], ["setup.exe", "data.bin"])

    def test_unrar_listing_combines_split_pieces_and_keeps_later_members(self) -> None:
        ext = RarSparseExtractor(self.volumes[0], volumes=self.volumes)
        ext._unrar_bin = "unrar"
        listing = """Details: RAR 5, solid, volume 1

        Name: split.bin
        Type: File
        Size: 12
 Packed size: 2
       Ratio: -->
  Pack-CRC32: 12345678

Details: RAR 5, solid, volume 2

        Name: split.bin
        Type: File
        Size: 12
 Packed size: 4
       Ratio: <--
       CRC32: 00000000

        Name: another.bin
        Type: File
        Size: 3
 Packed size: 1
       Ratio: 33%
       CRC32: 87654321
"""
        with patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=listing) as call:
            first, second = ext.get_entries()
        self.assertIn("-v", call.call_args.args[0])
        self.assertEqual((first.name, first.packed_size, first.unpacked_size, first.crc32), ("split.bin", 6, 12, 0))
        self.assertEqual((second.name, second.crc32), ("another.bin", 0x87654321))
        self.assertTrue(first.solid and second.solid)

    def test_external_decoder_retains_all_volumes(self) -> None:
        with patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"):
            ext = RarSparseExtractor(self.volumes[0], volumes=self.volumes)
            ext._unrar_bin = "unrar"

        ext.puncher = MagicMock()
        out_dir = self.dir / "extracted"
        done_vols: list[tuple[str, int]] = []
        saved_bytes: list[int] = []

        def fake_decode(cmd, target, size, cancel):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(size))

        with (
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
            patch("zeroextract.formats.rar_sparse.extract_to_file", side_effect=fake_decode) as mock_run,
        ):
            count = ext.extract(
                out_dir,
                on_space_saved=saved_bytes.append,
                on_volume_done=lambda p, i: done_vols.append((Path(p).name, i)),
            )

        self.assertEqual(count, 2)
        ext.puncher.punch_hole.assert_not_called()
        self.assertTrue((out_dir / "game_folder").is_dir())
        # Verify UnRAR was only invoked for the 2 file entries (not the directory)
        unrar_calls = [c for c in mock_run.call_args_list if c.args[0][0] == "unrar"]
        self.assertEqual(len(unrar_calls), 2)
        for v in self.volumes:
            self.assertTrue(v.exists())
        self.assertEqual(done_vols, [])
        self.assertEqual(saved_bytes, [])

    def test_cli_dry_run_and_extract_multi_volume_rar(self) -> None:
        out_dir = self.dir / "cli_out"
        stdout_buf = io.StringIO()

        def fake_decode(cmd, target, size, cancel):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(size))

        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
            patch("sys.stdout", stdout_buf),
        ):
            code = main([str(self.volumes[0]), "--dry-run"])

        self.assertEqual(code, 0)
        dry_output = stdout_buf.getvalue()
        self.assertIn("Volumes: 3", dry_output)
        self.assertIn("Members: 3", dry_output)
        self.assertIn("3072 bytes", dry_output)
        for v in self.volumes:
            self.assertTrue(v.exists())

        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
            patch("zeroextract.formats.rar_sparse.extract_to_file", side_effect=fake_decode),
            patch("sys.stdout", io.StringIO()),
        ):
            code = main([str(self.volumes[0]), "-o", str(out_dir)])

        self.assertEqual(code, 0)
        for v in self.volumes:
            self.assertTrue(v.exists())

    def test_default_output_dir_strips_multi_volume_suffixes(self) -> None:
        self.assertEqual(default_output_dir(self.dir / "game.part01.rar"), self.dir / "game")
        self.assertEqual(default_output_dir(self.dir / "game.7z.001"), self.dir / "game")
        self.assertEqual(default_output_dir(self.dir / "game.zip.001"), self.dir / "game")
        self.assertEqual(default_output_dir(self.dir / "game.z01"), self.dir / "game")
        self.assertEqual(default_output_dir(self.dir / "single.zip"), self.dir / "single")
        self.assertEqual(default_output_dir(self.dir / "single.rar"), self.dir / "single")

    def test_deduplicate_archive_inputs_collapses_same_volume_set(self) -> None:
        other = self.dir / "other.zip"
        other.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        deduped = deduplicate_archive_inputs(
            [str(self.volumes[1]), str(self.volumes[0]), str(other), str(self.volumes[2])]
        )
        self.assertEqual(len(deduped), 2)
        self.assertEqual(Path(deduped[0]).resolve(), self.volumes[0].resolve())
        self.assertEqual(Path(deduped[1]).resolve(), other.resolve())

    def test_cli_accepts_later_volume_or_multiple_parts_together(self) -> None:
        stdout_buf = io.StringIO()

        def fake_decode(cmd, target, size, cancel):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(size))

        # Dry-run starting from part02.rar resolves to part01.rar
        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
            patch("sys.stdout", stdout_buf),
        ):
            code = main([str(self.volumes[1]), "--dry-run"])

        self.assertEqual(code, 0)
        self.assertIn("game.part01.rar", stdout_buf.getvalue())
        self.assertIn("Volumes: 3", stdout_buf.getvalue())

        # Passing all 3 parts at once extracts cleanly into default 'game/' dir
        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
            patch("zeroextract.formats.rar_sparse.extract_to_file", side_effect=fake_decode),
            patch("sys.stdout", io.StringIO()),
        ):
            code = main([str(v) for v in self.volumes])

        self.assertEqual(code, 0)
        self.assertTrue((self.dir / "game" / "game_folder").is_dir())
        for v in self.volumes:
            self.assertTrue(v.exists())

    def test_gui_inspect_archive_entries_from_any_rar_volume(self) -> None:
        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=SAMPLE_UNRAR_LT_OUTPUT),
        ):
            items, volumes = _inspect_archive_entries(str(self.volumes[2]))

        self.assertEqual(len(volumes), 3)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[1].name, "game_folder/setup.exe")

    def test_rar4_store_streaming_extracts_split_file_and_unlinks_volumes_progressively(self) -> None:
        payload = b"ABCD" * 512 + b"EFGH" * 512
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        half = len(payload) // 2
        name_bytes = b"big.bin"

        def make_rar4_vol(slice_bytes: bytes, flags: int) -> bytes:
            # Archive header (0x73, 13 bytes)
            arc_hdr = struct.pack("<HBHH", 0, 0x73, 0x0011, 13) + b"\x00" * 6
            hsize = 32 + len(name_bytes)
            file_hdr = (
                struct.pack(
                    "<HBHHIIBIIBBHI",
                    0,
                    0x74,
                    flags,
                    hsize,
                    len(slice_bytes),
                    len(payload),
                    0,
                    crc,
                    0,
                    20,
                    0x30,  # Store (-m0)
                    len(name_bytes),
                    0x20,
                )
                + name_bytes
            )
            end_hdr = struct.pack("<HBHH", 0, 0x7B, 0x4000, 7)
            def checked(header):
                return struct.pack("<H", zlib.crc32(header[2:]) & 0xffff) + header[2:]
            end_hdr = struct.pack("<HBHH", 0, 0x7b, int(bool(flags & 2)), 7)
            return RAR4_SIGNATURE + checked(arc_hdr) + checked(file_hdr) + slice_bytes + checked(end_hdr)

        v1 = self.dir / "store.part01.rar"
        v2 = self.dir / "store.part02.rar"
        v1.write_bytes(make_rar4_vol(payload[:half], 0x8000 | 0x0002))  # LHD_SPLIT_AFTER
        v2.write_bytes(make_rar4_vol(payload[half:], 0x8000 | 0x0001))  # LHD_SPLIT_BEFORE

        lt_out = (
            "Name: big.bin\nType: File\n"
            f"Size: {len(payload)}\nPacked size: {half}\n"
        )
        done_vols: list[str] = []
        out_dir = self.dir / "store_out"

        with (
            patch.object(RarSparseExtractor, "_find_unrar", return_value="unrar"),
            patch("zeroextract.formats.rar_sparse.subprocess.check_output", return_value=lt_out),
        ):
            ext = RarSparseExtractor(v1, volumes=[v1, v2])
            count = ext.extract(out_dir, on_volume_done=lambda p, _i: done_vols.append(Path(p).name))

        self.assertEqual(count, 1)
        self.assertEqual((out_dir / "big.bin").read_bytes(), payload)
        self.assertFalse(v1.exists())
        self.assertFalse(v2.exists())
        self.assertEqual(done_vols, ["store.part01.rar", "store.part02.rar"])


class _UnseekableStream(io.RawIOBase):
    """Unseekable binary stream so zipfile writes bit-3 data descriptors."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def tell(self) -> int:
        raise io.UnsupportedOperation("tell")

    def seek(self, *args, **kwargs) -> int:
        raise io.UnsupportedOperation("seek")

    def write(self, b) -> int:
        self._buf.extend(b)
        return len(b)

    def getvalue(self) -> bytes:
        return bytes(self._buf)


class TestMultipartZipReclamation(unittest.TestCase):
    """Tests for resume deduplication and safe member-level multipart ZIP reclamation."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    @staticmethod
    def _sha256_crc_md5(data: bytes) -> tuple[str, int, str]:
        return (
            hashlib.sha256(data).hexdigest(),
            zlib.crc32(data) & 0xFFFFFFFF,
            hashlib.md5(data).hexdigest(),
        )

    def test_deduplicate_archive_inputs_collapses_remaining_parts_after_part01_deleted(self) -> None:
        # 1. RAR4 Store with .rar-store-journal.json sidecar after part01 is gone
        p1 = self.dir / "set_a.part01.rar"
        p2 = self.dir / "set_a.part02.rar"
        p3 = self.dir / "set_a.part03.rar"
        p2.write_bytes(b"vol2")
        p3.write_bytes(b"vol3")
        rar_sc = rar_store.sidecar(p1)
        rar_store.stage_manifest(
            rar_sc,
            {"version": 1, "volumes": [[p1.name, [0, 0, 4]], [p2.name, [0, 0, 4]], [p3.name, [0, 0, 4]]]},
        )

        self.assertEqual(deduplicate_archive_inputs([str(p2), str(p3)]), [str(p2.resolve())])
        self.assertEqual(deduplicate_archive_inputs([str(p1), str(p2), str(p3)]), [str(p2.resolve())])

        # 2. Multipart ZIP with .zip-multi-journal.json sidecar after .z01 is gone
        z1 = self.dir / "set_b.z01"
        z2 = self.dir / "set_b.z02"
        z_end = self.dir / "set_b.zip"
        z2.write_bytes(b"zvol2")
        z_end.write_bytes(b"zvol3")
        zip_sc = zip_journal_sidecar(z1)
        rar_store.stage_manifest(
            zip_sc,
            {"version": 1, "format": "multipart_zip", "volumes": [[z1.name, [0, 0, 5], 0, 5], [z2.name, [0, 0, 5], 5, 5], [z_end.name, [0, 0, 5], 10, 5]]},
        )

        self.assertEqual(deduplicate_archive_inputs([str(z2), str(z_end)]), [str(z2.resolve())])
        self.assertEqual(deduplicate_archive_inputs([str(z1), str(z2), str(z_end)]), [str(z2.resolve())])

    def test_multipart_zip_member_level_reclamation_and_crash_resume(self) -> None:
        files = {
            "m1.bin": os.urandom(28 * 1024),
            "m2.bin": os.urandom(28 * 1024),
            "m3.bin": os.urandom(28 * 1024),
            "m4.bin": os.urandom(28 * 1024),
            "m5.bin": os.urandom(28 * 1024),
        }
        vols = create_multi_part_zip(
            self.dir / "split_reclaim.zip",
            files,
            max_volume_size=24 * 1024,
            split_format="pkware",
            compression=zipfile.ZIP_STORED,
        )
        self.assertGreaterEqual(len(vols), 5)

        out_dir = self.dir / "out_reclaim"
        report = run_preflight(vols[0], output_dir=out_dir, min_headroom=0)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.strategy, "multipart_zip")
        self.assertEqual(report.reclamation_mode, "member_volume_unlink")

        # Cancel as soon as first volume is progressively unlinked mid-extraction
        cancel_ev = threading.Event()
        mid_unlinked: list[tuple[str, int, bool]] = []

        def on_vol_done(path: str, idx: int) -> None:
            mid_unlinked.append((Path(path).name, idx, (out_dir / "m5.bin").exists()))
            cancel_ev.set()

        with self.assertRaises(InterruptedError):
            MultiVolumeStreamer(vols[0]).extract_and_clean(
                out_dir,
                on_volume_done=on_vol_done,
                cushion=0,
                cancel_event=cancel_ev,
            )

        self.assertEqual(len(mid_unlinked), 1)
        self.assertEqual(mid_unlinked[0][0], vols[0].name)
        self.assertFalse(mid_unlinked[0][2], "Early volume must unlink BEFORE final member completes")
        self.assertFalse(vols[0].exists())
        self.assertTrue(vols[-1].exists())
        journal_p = zip_journal_sidecar(vols[0])
        self.assertTrue(journal_p.exists())

        # Resume passing remaining parts (even though .z01 is already gone)
        resumed_targets = deduplicate_archive_inputs([str(v) for v in vols[1:]])
        self.assertEqual(len(resumed_targets), 1)
        resume_report = run_preflight(resumed_targets[0], output_dir=out_dir, min_headroom=0)
        self.assertTrue(resume_report.ok, resume_report.errors)
        self.assertTrue(resume_report.is_resume)

        extracted = MultiVolumeStreamer(resumed_targets[0]).extract_and_clean(
            out_dir,
            cushion=0,
            journal_path=journal_p,
        )
        self.assertEqual(len(extracted), len(files))
        for name, expected in files.items():
            actual = (out_dir / name).read_bytes()
            self.assertEqual(self._sha256_crc_md5(actual), self._sha256_crc_md5(expected))
        self.assertFalse(any(v.exists() for v in vols))
        self.assertFalse(journal_p.exists())

    def test_reserved_windows_names_rejected_without_warnings(self) -> None:
        """Reserved Windows device names are rejected cleanly without Python 3.13+ warnings (N3)."""
        import warnings

        out_root = self.dir / "reserved_out"
        out_root.mkdir()
        for bad in ("CON", "nul.txt", "COM1.tar.gz", "LPT9", "conin$", "sub/PRN "):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                with self.assertRaises(CorruptionError):
                    rar_store.target_for(out_root, bad)
            self.assertEqual(
                [w for w in caught if issubclass(w.category, DeprecationWarning)],
                [],
            )
        safe = rar_store.target_for(out_root, "sub/console_report.txt")
        self.assertEqual(safe.name, "console_report.txt")

    def test_multipart_zip_unsafe_bit3_falls_back_to_full_retention(self) -> None:
        files = {
            "a.bin": os.urandom(30 * 1024),
            "b.bin": os.urandom(30 * 1024),
            "c.bin": os.urandom(30 * 1024),
        }
        stream = _UnseekableStream()
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as zf:
            for name, data in files.items():
                with zf.open(name, "w") as entry_f:
                    entry_f.write(data)
        raw = stream.getvalue()
        with zipfile.ZipFile(io.BytesIO(raw), "r") as chk_zf:
            self.assertTrue(any(info.flag_bits & 0x08 for info in chk_zf.infolist()))

        part_size = 24 * 1024
        vols: list[Path] = []
        parts = (len(raw) + part_size - 1) // part_size
        for i in range(parts):
            chunk = raw[i * part_size : (i + 1) * part_size]
            vp = self.dir / ("bit3.zip" if i == parts - 1 else f"bit3.z{i + 1:02d}")
            vp.write_bytes(chunk)
            vols.append(vp)
        self.assertGreaterEqual(len(vols), 3)

        out_dir = self.dir / "out_bit3"
        report = run_preflight(vols[0], output_dir=out_dir, min_headroom=0)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.reclamation_mode, "retain_until_complete")
        self.assertTrue(any("bit 3" in w.lower() for w in report.warnings))

        done_events: list[tuple[str, bool]] = []
        MultiVolumeStreamer(vols[0]).extract_and_clean(
            out_dir,
            on_volume_done=lambda p, _i: done_events.append((Path(p).name, (out_dir / "c.bin").exists())),
            cushion=0,
        )
        # All volumes must be retained until the final member 'c.bin' is published
        self.assertEqual(len(done_events), len(vols))
        self.assertTrue(all(c_exists for _, c_exists in done_events))
        for name, expected in files.items():
            self.assertEqual((out_dir / name).read_bytes(), expected)
        self.assertFalse(any(v.exists() for v in vols))

    def test_multipart_zip_modified_output_on_resume_rejected_preserves_sha256(self) -> None:
        files = {
            "m1.bin": os.urandom(28 * 1024),
            "m2.bin": os.urandom(28 * 1024),
            "m3.bin": os.urandom(28 * 1024),
        }
        vols = create_multi_part_zip(
            self.dir / "tamper_zip.zip",
            files,
            max_volume_size=24 * 1024,
            split_format="pkware",
            compression=zipfile.ZIP_STORED,
        )
        out_dir = self.dir / "out_tamper"
        cancel_ev = threading.Event()
        with self.assertRaises(InterruptedError):
            MultiVolumeStreamer(vols[0]).extract_and_clean(
                out_dir,
                on_volume_done=lambda _p, _i: cancel_ev.set(),
                cushion=0,
                cancel_event=cancel_ev,
            )

        # Tamper with already-extracted m1.bin
        m1_path = out_dir / "m1.bin"
        self.assertTrue(m1_path.exists())
        bad = bytearray(m1_path.read_bytes())
        bad[0] ^= 0xAA
        m1_path.write_bytes(bad)

        rem_vols = [v for v in vols if v.exists()]
        self.assertGreater(len(rem_vols), 0)
        before_sha = {v: hashlib.sha256(v.read_bytes()).hexdigest() for v in rem_vols}
        journal_p = zip_journal_sidecar(vols[0])

        rep = run_preflight(rem_vols[0], output_dir=out_dir, min_headroom=0)
        self.assertFalse(rep.ok)
        with self.assertRaisesRegex(CorruptionError, "Modified partial output"):
            MultiVolumeStreamer(rem_vols[0]).extract_and_clean(out_dir, cushion=0, journal_path=journal_p)
        for v, expected_sha in before_sha.items():
            self.assertEqual(hashlib.sha256(v.read_bytes()).hexdigest(), expected_sha)

    def test_multipart_zip_crash_after_durable_replace_before_completed_stage_resumes_cleanly(self) -> None:
        files = {
            "m1.bin": os.urandom(28 * 1024),
            "m2.bin": os.urandom(28 * 1024),
            "m3.bin": os.urandom(28 * 1024),
        }
        vols = create_multi_part_zip(
            self.dir / "pub_crash.zip",
            files,
            max_volume_size=24 * 1024,
            split_format="pkware",
            compression=zipfile.ZIP_STORED,
        )
        self.assertGreaterEqual(len(vols), 3)
        out_dir = self.dir / "out_pub_crash"
        journal_p = zip_journal_sidecar(vols[0]).resolve()

        real_stage = rar_store.stage_manifest
        stage_calls = 0

        def fail_after_durable_replace(j_path: Path, state: dict) -> None:
            nonlocal stage_calls
            if (
                j_path.resolve() == journal_p.resolve()
                and "m1.bin" in state.get("completed_members", [])
                and state.get("publishing") is None
                and (out_dir / "m1.bin").exists()
            ):
                stage_calls += 1
                raise OSError("injected crash after durable_replace before completed_members stage")
            real_stage(j_path, state)

        with patch.object(rar_store, "stage_manifest", side_effect=fail_after_durable_replace):
            with self.assertRaisesRegex(OSError, "after durable_replace"):
                MultiVolumeStreamer(vols[0]).extract_and_clean(out_dir, cushion=0, journal_path=journal_p)
        self.assertEqual(stage_calls, 1)

        self.assertTrue((out_dir / "m1.bin").exists())
        saved_state = rar_store.load_manifest(journal_p)
        self.assertEqual(saved_state.get("publishing"), "m1.bin")
        self.assertEqual(saved_state.get("completed_members"), [])

        # Resume must reconcile 'publishing' m1.bin and complete remaining members
        rep = run_preflight(vols[0], output_dir=out_dir, min_headroom=0)
        self.assertTrue(rep.ok, rep.errors)
        self.assertTrue(rep.is_resume)

        extracted = MultiVolumeStreamer(vols[0]).extract_and_clean(out_dir, cushion=0, journal_path=journal_p)
        self.assertEqual(len(extracted), len(files))
        for name, expected in files.items():
            actual = (out_dir / name).read_bytes()
            self.assertEqual(self._sha256_crc_md5(actual), self._sha256_crc_md5(expected))
        self.assertFalse(any(v.exists() for v in vols))
        self.assertFalse(journal_p.exists())


if __name__ == "__main__":
    unittest.main()
