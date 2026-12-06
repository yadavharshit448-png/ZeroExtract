"""Regression tests for solid decoder stream boundaries and staging."""

import sys
import threading
import zlib

import pytest

from zeroextract.formats.external import SolidDecoder


def _decoder(payload: bytes, returncode: int = 0) -> list[str]:
    script = f"import sys; sys.stdout.buffer.write({payload!r}); sys.exit({returncode})"
    return [sys.executable, "-c", script]


def test_solid_decoder_saves_distinct_members_and_empty_file(tmp_path):
    members = (("empty", b""), ("first", b"aaa"), ("nested/second", b"bbb"))
    with SolidDecoder(_decoder(b"aaabbb"), len(members), None) as decoder:
        for name, payload in members:
            target = tmp_path / name
            expected_crc = zlib.crc32(payload)
            assert decoder.try_extract(target, len(payload), expected_crc) == expected_crc
            assert target.read_bytes() == payload


def test_solid_decoder_rejects_mismatched_payload_after_verified_commit(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    with SolidDecoder(_decoder(b"aaaCCC"), 2, None) as decoder:
        assert decoder.try_extract(first, 3, zlib.crc32(b"aaa")) == zlib.crc32(b"aaa")
        assert decoder.try_extract(second, 3, zlib.crc32(b"bbb")) is None
        assert decoder.try_extract(second, 3, zlib.crc32(b"bbb")) is None
    assert first.read_bytes() == b"aaa"
    assert not second.exists()
    assert not second.with_suffix(".unpack_part").exists()


def test_solid_decoder_requires_success_before_final_commit(tmp_path):
    first = tmp_path / "first"
    target = tmp_path / "last"
    with SolidDecoder(_decoder(b"doneokay", returncode=1), 2, None) as decoder:
        assert decoder.try_extract(first, 4, zlib.crc32(b"done")) == zlib.crc32(b"done")
        with pytest.raises(ValueError, match="Decoder failed"):
            decoder.try_extract(target, 4, zlib.crc32(b"okay"))
    assert first.read_bytes() == b"done"
    assert not target.exists()
    assert not target.with_suffix(".unpack_part").exists()


def test_solid_decoder_cancel_leaves_already_verified_file_intact(tmp_path):
    cancel = threading.Event()
    first = tmp_path / "first"
    second = tmp_path / "second"
    with SolidDecoder(_decoder(b"ab"), 2, cancel) as decoder:
        assert decoder.try_extract(first, 1, zlib.crc32(b"a")) == zlib.crc32(b"a")
        cancel.set()
        with pytest.raises(InterruptedError):
            decoder.try_extract(second, 1, zlib.crc32(b"b"))
    assert first.read_bytes() == b"a"
    assert not second.exists()
    assert not second.with_suffix(".unpack_part").exists()


def test_solid_decoder_cancel_stops_a_decoder_blocked_on_stdout(tmp_path):
    cancel = threading.Event()
    timer = threading.Timer(0.2, cancel.set)
    target = tmp_path / "waiting"
    command = [sys.executable, "-c", "import time; time.sleep(15)"]
    with SolidDecoder(command, 1, cancel) as decoder:
        timer.start()
        try:
            with pytest.raises(InterruptedError):
                decoder.try_extract(target, 1, zlib.crc32(b"a"))
        finally:
            timer.cancel()
            timer.join()
    assert not target.exists()
    assert not target.with_suffix(".unpack_part").exists()
