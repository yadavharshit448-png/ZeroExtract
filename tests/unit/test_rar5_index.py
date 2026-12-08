import io
import os
from pathlib import Path
import subprocess
import zlib

import pytest

from zeroextract.formats.rar5_index import SIGNATURE, UnsupportedRar5, scan_rar5
from zeroextract.safety.exceptions import CorruptionError


def vint(n):
    result = bytearray()
    while n >= 128:
        result.append((n & 127) | 128)
        n >>= 7
    return bytes(result + bytes([n]))


def block(kind, flags, fields, payload=b'', extra=b''):
    body = vint(kind) + vint(flags)
    if flags & 1:
        body += vint(len(extra))
    if flags & 2:
        body += vint(len(payload))
    body += fields + extra
    header = vint(len(body)) + body
    return (zlib.crc32(header) & 0xffffffff).to_bytes(4, 'little') + header + payload


def archive(*, main_flags=0, file_extra=b'', file_block_flags=2, comp=0, name=b'a.txt'):
    content = b'hello'
    main = block(1, 0, vint(main_flags))
    fields = vint(4) + vint(len(content)) + vint(0) + (zlib.crc32(content) & 0xffffffff).to_bytes(4, 'little') + vint(comp) + vint(0) + vint(len(name)) + name
    file = block(2, file_block_flags | (1 if file_extra else 0), fields, content, file_extra)
    return SIGNATURE + main + file + block(5, 0, vint(0))


def test_member_extent_and_crc():
    raw = archive()
    member, = scan_rar5(io.BytesIO(raw))
    assert raw[member.offset:member.offset + member.packed_size] == b'hello'
    assert member.name == 'a.txt' and member.unpacked_size == 5
    assert member.crc32 == zlib.crc32(b'hello')


@pytest.mark.parametrize('raw', [archive(main_flags=4), archive(main_flags=1), archive(comp=64), archive(file_block_flags=10), archive(file_extra=b'\x01\x01'), archive(file_extra=b'\x01\x05'), archive(name=b'../file')])
def test_unsupported_features_fail_closed(raw):
    with pytest.raises(UnsupportedRar5):
        scan_rar5(io.BytesIO(raw))


def test_header_checksum_and_truncation_rejected():
    raw = bytearray(archive())
    raw[8] ^= 1
    with pytest.raises(CorruptionError):
        scan_rar5(io.BytesIO(raw))
    with pytest.raises(CorruptionError):
        scan_rar5(io.BytesIO(archive()[:-1]))


def test_official_rar_no_quick_open(tmp_path):
    executable = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'WinRAR' / 'Rar.exe'
    if not executable.is_file():
        pytest.skip('Official RAR executable unavailable')
    first, second = tmp_path / 'first.txt', tmp_path / 'second.txt'
    first.write_bytes(b'first test' * 5000)
    second.write_bytes(b'second test' * 5000)
    target = tmp_path / 'test.rar'
    subprocess.run([str(executable), 'a', '-idq', '-ma5', '-qo-', '-ep', str(target), str(first), str(second)], check=True)
    with target.open('rb') as stream:
        members = scan_rar5(stream)
    assert [x.name for x in members] == ['first.txt', 'second.txt']
    assert [x.crc32 for x in members] == [zlib.crc32(first.read_bytes()), zlib.crc32(second.read_bytes())]
