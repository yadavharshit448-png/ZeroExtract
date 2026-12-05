"""Darwin bindings for deallocating aligned ranges in sparse files."""

import fcntl
import struct

# XNU's fpunchhole_t: two unsigned 32-bit fields followed by two off_t fields.
_PUNCH_HOLE = getattr(fcntl, "F_PUNCHHOLE", 99)
_PUNCH_RANGE = struct.Struct("=IIqq")


def punch_hole(fd: int, offset: int, length: int) -> None:
    fcntl.fcntl(fd, _PUNCH_HOLE, _PUNCH_RANGE.pack(0, 0, offset, length))
