"""Conservative, read-only index of independent 7z streams.

This module never changes archives. Unsupported layouts raise Unsupported7z, so
callers must retain the source and use the existing external decoder path.
"""
from __future__ import annotations

import lzma
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path


class Unsupported7z(ValueError):
    """The archive is corrupt or outside the independently verifiable subset."""


@dataclass(frozen=True)
class Stream:
    offset: int
    packed_size: int
    size: int
    crc32: int
    method: bytes
    properties: bytes


class _Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, n):
        if n < 0 or n > len(self.data) - self.pos:
            raise Unsupported7z('Truncated 7z metadata')
        result = self.data[self.pos:self.pos+n]
        self.pos += n
        return result

    def byte(self):
        return self.take(1)[0]

    def number(self):
        first = self.byte()
        mask = 0x80
        value = 0
        for i in range(8):
            if not first & mask:
                return value | ((first & (mask - 1)) << (8 * i))
            value |= self.byte() << (8 * i)
            mask >>= 1
        return value

    def expect(self, value):
        if self.byte() != value:
            raise Unsupported7z('Unsupported 7z metadata layout')


def _digests(r, count):
    all_defined = r.byte()
    if all_defined == 1:
        defined = [True] * count
    elif all_defined == 0:
        bits = r.take((count + 7) // 8)
        defined = [bool(bits[i // 8] & (0x80 >> (i % 8))) for i in range(count)]
    else:
        raise Unsupported7z('Invalid digest definition')
    return [struct.unpack('<I', r.take(4))[0] if bit else None for bit in defined]


def _streams(r, archive_size):
    r.expect(6)
    pos, count = r.number(), r.number()
    if not 0 < count <= 100000:
        raise Unsupported7z('Invalid stream count')
    r.expect(9)
    packed = [r.number() for _ in range(count)]
    marker = r.byte()
    if marker == 10:
        _digests(r, count)
        marker = r.byte()
    if marker != 0:
        raise Unsupported7z('Unsupported pack properties')
    r.expect(7)
    r.expect(11)
    if r.number() != count or r.byte() != 0:
        raise Unsupported7z('Streams are not independent')
    coders = []
    for _ in range(count):
        if r.number() != 1:
            raise Unsupported7z('Multiple coders in folder')
        flags = r.byte()
        if flags & 0xd0 or not flags & 15:
            raise Unsupported7z('Complex or invalid coder')
        method = r.take(flags & 15)
        props = r.take(r.number()) if flags & 0x20 else b''
        if not ((method == b'\x00' and not props) or
                (method == b'\x21' and len(props) == 1 and props[0] <= 40) or
                (method == b'\x03\x01\x01' and len(props) == 5 and props[0] < 225)):
            raise Unsupported7z('Unsupported compression method')
        coders.append((method, props))
    r.expect(12)
    sizes = [r.number() for _ in range(count)]
    marker = r.byte()
    crcs = [None] * count
    if marker == 10:
        crcs = _digests(r, count)
        marker = r.byte()
    if marker != 0:
        raise Unsupported7z('Unsupported folder properties')
    marker = r.byte()
    if marker == 8:
        marker = r.byte()
        if marker == 13:
            if any(r.number() != 1 for _ in range(count)):
                raise Unsupported7z('Solid folder')
            marker = r.byte()
        if marker == 10:
            missing = sum(c is None for c in crcs)
            extra = iter(_digests(r, missing))
            crcs = [next(extra) if c is None else c for c in crcs]
            marker = r.byte()
        if marker != 0:
            raise Unsupported7z('Unsupported substream properties')
        marker = r.byte()
    if marker != 0 or any(c is None for c in crcs):
        raise Unsupported7z('Missing independent stream checksums')
    offset = 32 + pos
    streams = []
    for p, size, crc, (method, props) in zip(packed, sizes, crcs, coders):
        if offset > archive_size or p > archive_size - offset:
            raise Unsupported7z('Packed stream outside archive')
        streams.append(Stream(offset, p, size, crc, method, props))
        offset += p
    return streams


def decode_stream(source, stream, output, max_size=None):
    """Decode one independent stream, validating size, end marker and CRC.

    Output must be disposable staging; it can contain partial data on failure.
    """
    if max_size is not None and stream.size > max_size:
        raise Unsupported7z('Unpacked stream exceeds limit')
    source.seek(stream.offset)
    if stream.method == b'\x21':
        prop = stream.properties[0]
        dictionary = 0xffffffff if prop == 40 else (2 | (prop & 1)) << (prop // 2 + 11)
        if dictionary > 256 * 1024 * 1024:
            raise Unsupported7z('LZMA2 dictionary exceeds safety limit')
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA2, 'dict_size': dictionary}])
    elif stream.method == b'\x03\x01\x01':
        prop = stream.properties[0]
        lc = prop % 9
        lp = (prop // 9) % 5
        pb = prop // 45
        dictionary = max(4096, int.from_bytes(stream.properties[1:], 'little'))
        if dictionary > 256 * 1024 * 1024 or lc + lp > 4:
            raise Unsupported7z('LZMA properties exceed safety limit')
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': dictionary, 'lc': lc, 'lp': lp, 'pb': pb}])
    else:
        decoder = None
    remaining, total, crc = stream.packed_size, 0, 0
    while remaining:
        data = source.read(min(remaining, 1024 * 1024))
        if not data:
            raise Unsupported7z('Truncated packed stream')
        remaining -= len(data)
        if decoder:
            try:
                data = decoder.decompress(data, max_length=stream.size - total + 1)
                while not decoder.needs_input and not decoder.eof:
                    total += len(data)
                    if total > stream.size:
                        raise Unsupported7z('Excess unpacked data')
                    output.write(data)
                    crc = zlib.crc32(data, crc)
                    data = decoder.decompress(b'', max_length=stream.size - total + 1)
            except (lzma.LZMAError, EOFError) as exc:
                raise Unsupported7z('Invalid compressed stream') from exc
            if decoder.eof and (decoder.unused_data or remaining):
                raise Unsupported7z('Trailing packed data')
        total += len(data)
        if total > stream.size:
            raise Unsupported7z('Excess unpacked data')
        output.write(data)
        crc = zlib.crc32(data, crc)
    if (decoder and stream.method == b'\x21' and not decoder.eof) or total != stream.size or crc & 0xffffffff != stream.crc32:
        raise Unsupported7z('Stream size or CRC mismatch')


def read_stream_index(path):
    """Return verified independent stream metadata; no names or reclaim rights.

    The caller must independently establish file-to-stream mapping, exclusions,
    durability and crash recovery before any destructive operation.
    """
    path = Path(path)
    with path.open('rb') as f:
        length = f.seek(0, 2)
        f.seek(0)
        head = f.read(32)
        if len(head) != 32 or head[:6] != b'7z\xbc\xaf\x27\x1c' or head[6] != 0:
            raise Unsupported7z('Invalid 7z signature')
        if zlib.crc32(head[12:32]) & 0xffffffff != struct.unpack_from('<I', head, 8)[0]:
            raise Unsupported7z('Invalid start header CRC')
        offset, size, crc = struct.unpack_from('<QQI', head, 12)
        if size > 16 * 1024 * 1024 or offset > length - 32 or size > length - 32 - offset:
            raise Unsupported7z('Invalid next header range')
        f.seek(32 + offset)
        header = f.read(size)
        if zlib.crc32(header) & 0xffffffff != crc:
            raise Unsupported7z('Invalid next header CRC')
        r = _Reader(header)
        marker = r.byte()
        if marker == 0x17:
            encoded = _streams(r, length)
            if len(encoded) != 1 or r.pos != len(header):
                raise Unsupported7z('Unsupported encoded header')
            import io
            decoded = io.BytesIO()
            decode_stream(f, encoded[0], decoded, 16 * 1024 * 1024)
            r = _Reader(decoded.getvalue())
            marker = r.byte()
        if marker != 1:
            raise Unsupported7z('Missing header')
        r.expect(4)
        streams = _streams(r, length)
        # This index is deliberately not a complete 7z parser and grants no
        # permission to reclaim any bytes, including when a stream is valid.
        return streams
