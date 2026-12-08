"""Conservative, read-only eligibility map for independently compressed RAR5 files.

This is not an extraction or reclamation implementation. The caller must not
use offsets to modify an archive without independently proving decoder behavior,
output durability, archive identity, and crash recovery.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import stat
import zlib

from zeroextract.safety.exceptions import CorruptionError

SIGNATURE = b"Rar!\x1a\x07\x01\x00"
MAX_HEADER = 2 * 1024 * 1024


class UnsupportedRar5(ValueError):
    """A valid-looking feature is outside this deliberately narrow profile."""


@dataclass(frozen=True)
class Member:
    name: str
    offset: int
    packed_size: int
    unpacked_size: int
    crc32: int
    is_dir: bool


def _vint(f, limit=10):
    value = 0
    encoded = bytearray()
    for i in range(limit):
        b = f.read(1)
        if len(b) != 1:
            raise CorruptionError("Truncated RAR5 integer")
        encoded += b
        if i == 9 and b[0] > 1:
            raise CorruptionError("RAR5 integer overflow")
        value |= (b[0] & 127) << (7 * i)
        if not b[0] & 128:
            return value, bytes(encoded)
    raise CorruptionError("RAR5 integer too long")


def _number(f):
    return _vint(f)[0]


def _exact(f, count):
    b = f.read(count)
    if len(b) != count:
        raise CorruptionError("Truncated RAR5 header")
    return b


def _records(data):
    f = io.BytesIO(data)
    while f.tell() < len(data):
        size = _number(f)
        if not size or size > len(data) - f.tell():
            raise CorruptionError("Invalid RAR5 extra record size")
        record = io.BytesIO(_exact(f, size))
        yield _number(record), record.read()


def scan_rar5(source):
    """Return validated member extents from a narrow single-volume RAR5 profile.

    Requires CRC32 for each file. Unknown blocks/features are rejected. Quick
    Open is rejected because a decoder may use cached headers instead of the
    real headers checked here. The stream position is unspecified on return.
    """
    source.seek(0, 2)
    end = source.tell()
    source.seek(0)
    if _exact(source, 8) != SIGNATURE:
        raise UnsupportedRar5("Not a plain RAR5 archive")
    members = []
    names = set()
    seen_main = False
    seen_end = False
    while source.tell() < end:
        crc = int.from_bytes(_exact(source, 4), "little")
        size, raw_size = _vint(source, 3)
        if size > MAX_HEADER or size > end - source.tell():
            raise CorruptionError("Invalid RAR5 header extent")
        data = _exact(source, size)
        if zlib.crc32(raw_size + data) & 0xffffffff != crc:
            raise CorruptionError("RAR5 header CRC mismatch")
        f = io.BytesIO(data)
        kind, flags = _number(f), _number(f)
        if flags & ~7:
            raise UnsupportedRar5("Split, dependent or unknown block flags")
        extra_size = _number(f) if flags & 1 else 0
        packed = _number(f) if flags & 2 else 0
        if extra_size > size - f.tell():
            raise CorruptionError("Invalid RAR5 extra area")
        fields_end = size - extra_size
        if packed > end - source.tell():
            raise CorruptionError("RAR5 payload exceeds archive")
        extra = data[fields_end:]
        # Keep field reads within the non-extra part of the header.
        f = io.BytesIO(data[f.tell():fields_end])
        if kind == 1:
            if seen_main or members or packed:
                raise CorruptionError("Invalid main header position")
            seen_main = True
            archive_flags = _number(f)
            if archive_flags & ~0x10:
                raise UnsupportedRar5("Volume, solid, recovery or unknown archive flags")
            for rec_type, rec_data in _records(extra):
                if rec_type == 1:
                    locator = io.BytesIO(rec_data)
                    locator_flags = _number(locator)
                    if locator_flags & ~3:
                        raise UnsupportedRar5("Unknown locator flags")
                    if locator_flags & 1 and _number(locator):
                        raise UnsupportedRar5("Quick Open needs decoder consistency proof")
                    if locator_flags & 2 and _number(locator):
                        raise UnsupportedRar5("Recovery record")
                    if locator.read():
                        raise CorruptionError("Invalid locator record")
                elif rec_type != 2:
                    raise UnsupportedRar5("Unknown main extra record")
        elif kind in (2, 3):
            if not seen_main:
                raise CorruptionError("Missing main header")
            file_flags = _number(f)
            if file_flags & ~7:
                raise UnsupportedRar5("Unknown file size or flags")
            unpacked, attrs = _number(f), _number(f)
            if file_flags & 2:
                _exact(f, 4)
            checksum = int.from_bytes(_exact(f, 4), "little") if file_flags & 4 else None
            comp, host, name_len = _number(f), _number(f), _number(f)
            try:
                name = _exact(f, name_len).decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise UnsupportedRar5("Non-UTF-8 name") from exc
            if f.read():
                raise UnsupportedRar5("Unknown file header fields")
            if kind == 3:
                # QO may cause the external decoder to see a different listing.
                raise UnsupportedRar5("Service headers require decoder consistency proof")
            if comp & 0x40 or comp & 0x3f > 1 or ((comp >> 7) & 7) > 5:
                raise UnsupportedRar5("Solid or unsupported compression")
            if host not in (0, 1):
                raise UnsupportedRar5("Unknown host OS")
            if host == 1 and stat.S_IFMT(attrs) not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise UnsupportedRar5("Non-regular Unix entry")
            for rec_type, _ in _records(extra):
                if rec_type not in (2, 3, 6):
                    raise UnsupportedRar5("Encryption, redirection or unknown file extra")
            directory = bool(file_flags & 1)
            if not name or '\x00' in name or '\ufffe' in name or '\\' in name or name.startswith('/') or any(x in ('', '.', '..') for x in name.split('/')) or ':' in name:
                raise UnsupportedRar5("Ambiguous member name")
            if name.casefold() in names:
                raise UnsupportedRar5("Duplicate member name")
            names.add(name.casefold())
            if directory and (packed or unpacked):
                raise CorruptionError("Directory contains data")
            if not directory and checksum is None:
                raise UnsupportedRar5("File lacks CRC32")
            members.append(Member(name, source.tell(), packed, unpacked, checksum or 0, directory))
        elif kind == 5:
            if not seen_main or packed or extra or _number(f) or f.read():
                raise UnsupportedRar5("Invalid or split end marker")
            seen_end = True
            break
        else:
            raise UnsupportedRar5("Encrypted or unknown block")
        if f.read():
            raise UnsupportedRar5("Unknown header fields")
        source.seek(packed, 1)
    if not seen_main or not seen_end:
        raise CorruptionError("RAR5 archive lacks end marker")
    return tuple(members)

