import io
import lzma
import struct
import zlib

import pytest

from zeroextract.formats.sevenz_index import Unsupported7z, decode_stream, read_stream_index


def _number(n):
    if n < 128:
        return bytes([n])
    for width in range(1, 8):
        if n < (1 << (7 + 7 * width)):
            prefix = (0xff << (8 - width)) & 0xff
            return bytes([prefix | (n >> (8 * width))]) + (n & ((1 << (8 * width)) - 1)).to_bytes(width, 'little')
    return b'\xff' + n.to_bytes(8, 'little')


def _archive(data):
    prop = b'\x10'
    packed = lzma.compress(data, format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA2, 'dict_size': 1 << 20}])
    crc = zlib.crc32(data)
    streams = (b'\x06\x00\x01\x09' + _number(len(packed)) + b'\x00\x07\x0b\x01\x00'
               + b'\x01\x21\x21\x01' + prop + b'\x0c' + _number(len(data))
               + b'\x0a\x01' + struct.pack('<I', crc) + b'\x00\x00')
    name = b'\x00' + 'data.bin\x00'.encode('utf-16-le')
    header = b'\x01\x04' + streams + b'\x05\x01\x11' + _number(len(name)) + name + b'\x00\x00'
    start = struct.pack('<QQI', len(packed), len(header), zlib.crc32(header))
    return b'7z\xbc\xaf\x27\x1c\x00\x04' + struct.pack('<I', zlib.crc32(start)) + start + packed + header


def test_independent_stream_decode_and_corruption(tmp_path):
    payload = b'Independent block test' * 30000
    archive = tmp_path / 'test.7z'
    archive.write_bytes(_archive(payload))
    [stream] = read_stream_index(archive)
    out = io.BytesIO()
    with archive.open('rb') as src:
        decode_stream(src, stream, out)
    assert out.getvalue() == payload
    with archive.open('r+b') as f:
        f.seek(stream.offset + 3)
        byte = f.read(1)
        f.seek(-1, 1)
        f.write(bytes([byte[0] ^ 1]))
    with archive.open('rb') as src, pytest.raises(Unsupported7z):
        decode_stream(src, stream, io.BytesIO())


def test_invalid_header_crc_is_rejected(tmp_path):
    archive = tmp_path / 'bad.7z'
    blob = bytearray(_archive(b'data'))
    blob[12] ^= 1
    archive.write_bytes(blob)
    with pytest.raises(Unsupported7z, match='CRC'):
        read_stream_index(archive)


def test_rejects_non_independent_folders(tmp_path):
    blob = bytearray(_archive(b'test payload'))
    next_offset = struct.unpack_from('<Q', blob, 12)[0]
    header_offset = 32 + next_offset
    header = bytearray(blob[header_offset:])
    marker = header.index(b'\x07\x0b\x01\x00')
    header[marker + 2] = 2
    blob[header_offset:] = header
    struct.pack_into('<I', blob, 28, zlib.crc32(header))
    struct.pack_into('<I', blob, 8, zlib.crc32(blob[12:32]))
    archive = tmp_path / 'solid.7z'
    archive.write_bytes(blob)
    with pytest.raises(Unsupported7z, match='independent'):
        read_stream_index(archive)


def test_rejects_output_budget(tmp_path):
    archive = tmp_path / 'test.7z'
    archive.write_bytes(_archive(b'hello'))
    [stream] = read_stream_index(archive)
    with archive.open('rb') as src, pytest.raises(Unsupported7z, match='limit'):
        decode_stream(src, stream, io.BytesIO(), max_size=4)


def test_encoded_header_with_lzma1(tmp_path):
    plain = _archive(b'hello world')
    offset, size, _ = struct.unpack_from('<QQI', plain, 12)
    header = plain[32 + offset:32 + offset + size]
    packed_header = lzma.compress(header, format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': 4096, 'lc': 3, 'lp': 0, 'pb': 2}])
    stream_info = (b'\x17\x06' + _number(offset) + b'\x01\x09' + _number(len(packed_header))
                   + b'\x00\x07\x0b\x01\x00\x01\x23\x03\x01\x01\x05\x5d\x00\x10\x00\x00'
                   + b'\x0c' + _number(len(header)) + b'\x0a\x01' + struct.pack('<I', zlib.crc32(header))
                   + b'\x00\x00')
    start = struct.pack('<QQI', offset + len(packed_header), len(stream_info), zlib.crc32(stream_info))
    blob = plain[:8] + struct.pack('<I', zlib.crc32(start)) + start + plain[32:32 + offset] + packed_header + stream_info
    archive = tmp_path / 'encoded.7z'
    archive.write_bytes(blob)
    [stream] = read_stream_index(archive)
    with archive.open('rb') as src:
        result = io.BytesIO()
        decode_stream(src, stream, result)
    assert result.getvalue() == b'hello world'


def _rewrite_plain_header(blob, edit):
    data = bytearray(blob)
    off, size, _ = struct.unpack_from('<QQI', data, 12)
    start = 32 + off
    header = bytearray(data[start:start + size])
    edit(header)
    data[start:start + size] = header
    struct.pack_into('<I', data, 28, zlib.crc32(header))
    struct.pack_into('<I', data, 8, zlib.crc32(data[12:32]))
    return data


def test_maps_file_and_rejects_traversal(tmp_path):
    from zeroextract.formats.sevenz_index import read_archive_index
    archive = tmp_path / 'map.7z'
    archive.write_bytes(_archive(b'example'))
    [member] = read_archive_index(archive)
    assert member.name == 'data.bin' and not member.is_dir and member.stream.size == 7
    def traverse(header):
        name = 'data.bin'.encode('utf-16-le')
        pos = header.index(name)
        header[pos:pos + len(name)] = '../x.bin'.encode('utf-16-le')
    archive.write_bytes(_rewrite_plain_header(_archive(b'example'), traverse))
    with pytest.raises((Unsupported7z, ValueError)):
        read_archive_index(archive)


def test_rejects_stream_overlapping_header(tmp_path):
    archive = tmp_path / 'overlap.7z'
    blob = bytearray(_archive(b'example'))
    # Change PackPos from zero to the next-header offset; repair both CRCs.
    offset = struct.unpack_from('<Q', blob, 12)[0]
    assert offset < 128
    blob = _rewrite_plain_header(blob, lambda header: header.__setitem__(3, offset))
    archive.write_bytes(blob)
    with pytest.raises(Unsupported7z, match='overlap'):
        read_stream_index(archive)


def test_native_extract_publishes_verified_data_and_keeps_source(tmp_path):
    import hashlib
    from zeroextract.formats.sevenz_native import extract_native, plan_native
    payload = b'hello verified native extraction' * 20000
    archive = tmp_path / 'source.7z'
    archive.write_bytes(_archive(payload))
    source = archive.read_bytes()
    out = tmp_path / 'out'
    progress, commits = [], []
    assert plan_native(archive, out).total_size == len(payload)
    assert extract_native(archive, out, progress_cb=lambda *v: progress.append(v),
                          on_member_committed=lambda *v: commits.append(v)) == 1
    assert (out / 'data.bin').read_bytes() == payload
    assert archive.read_bytes() == source
    assert progress[-1][1] == len(payload)
    assert commits == [('data.bin', len(payload), zlib.crc32(payload), hashlib.sha256(payload).hexdigest())]


def test_native_corruption_does_not_publish(tmp_path):
    from zeroextract.formats.sevenz_native import extract_native
    from zeroextract.safety.exceptions import CorruptionError
    archive = tmp_path / 'source.7z'
    blob = bytearray(_archive(b'check this block' * 3000))
    blob[35] ^= 1
    archive.write_bytes(blob)
    out = tmp_path / 'out'
    with pytest.raises(CorruptionError):
        extract_native(archive, out)
    assert not (out / 'data.bin').exists()
    assert not (out / 'data.bin.unpack_part').exists()


def test_native_cancellation_does_not_publish(tmp_path):
    import threading
    from zeroextract.formats.sevenz_native import extract_native
    archive = tmp_path / 'source.7z'
    archive.write_bytes(_archive(b'x' * (3 * 1024 * 1024)))
    event = threading.Event()
    out = tmp_path / 'out'
    with pytest.raises(InterruptedError):
        extract_native(archive, out, cancel_event=event, progress_cb=lambda *_: event.set())
    assert not (out / 'data.bin').exists()
    assert not (out / 'data.bin.unpack_part').exists()
    assert archive.exists()


def test_native_existing_output_is_not_overwritten(tmp_path):
    from zeroextract.formats.sevenz_native import extract_native
    archive = tmp_path / 'source.7z'
    archive.write_bytes(_archive(b'data'))
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'data.bin').write_bytes(b'existing')
    with pytest.raises(FileExistsError):
        extract_native(archive, out)
    assert (out / 'data.bin').read_bytes() == b'existing'


def test_native_preflight_rejects_insufficient_space_before_output(tmp_path, monkeypatch):
    import errno
    import shutil
    from zeroextract.formats.sevenz_native import extract_native
    archive = tmp_path / 'source.7z'
    archive.write_bytes(_archive(b'data'))
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, 'disk_usage', lambda _: usage._replace(free=0))
    out = tmp_path / 'out'
    with pytest.raises(OSError) as error:
        extract_native(archive, out)
    assert error.value.errno == errno.ENOSPC
    assert not out.exists()


def test_native_7z_is_used_by_cli_and_inspection_without_external_decoder(tmp_path, monkeypatch):
    from zeroextract.app.inspect import inspect_archive
    from zeroextract.app.preflight import run_preflight
    from zeroextract.cli.main import main
    from zeroextract.formats.sevenz_sparse import SevenZSparseExtractor

    def no_external(*args, **kwargs):
        raise AssertionError("Native input should not start an external decoder")

    monkeypatch.setattr(SevenZSparseExtractor, "get_entries", no_external)
    source = tmp_path / "data.7z"
    output = tmp_path / "output"
    payload = b"Native extraction without a decoder.\n"
    original = _archive(payload)
    source.write_bytes(original)

    inspected = inspect_archive(source)
    report = run_preflight(source, output)
    assert report.ok
    assert report.strategy == "sevenz_native"
    assert "all native 7z streams & CRC32 checks" in report.verified_items
    assert len(inspected.entries) == 1
    assert main([str(source), "-o", str(output)]) == 0
    assert (output / inspected.entries[0].name).read_bytes() == payload
    assert source.read_bytes() == original


def test_native_7z_cli_refuses_corrupt_stream_before_writing(tmp_path):
    from zeroextract.cli.main import main

    source = tmp_path / "data.7z"
    output = tmp_path / "output"
    corrupted = bytearray(_archive(b"example payload" * 40))
    corrupted[33] ^= 0xFF
    source.write_bytes(corrupted)
    assert main([str(source), "-o", str(output)]) == 1
    assert not output.exists()
    assert source.read_bytes() == bytes(corrupted)
