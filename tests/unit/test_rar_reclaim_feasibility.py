"""Empirical decoder check, not a production reclamation strategy.

This optional test requires the official RAR and UnRAR programs and a filesystem
with sparse-range queries. It demonstrates only the tested non-solid case.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from zeroextract.formats.rar_sparse import parse_rar5_entries
from zeroextract.fs.sparse import SparseError, SparsePuncher


def _executable(name):
    found = shutil.which(name)
    if found:
        return found
    candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "WinRAR" / (name + ".exe")
    return str(candidate) if candidate.is_file() else None


def test_unrar_reads_later_independent_member_after_sparse_reclaim(tmp_path):
    rar, unrar = _executable("Rar"), _executable("UnRAR")
    if not rar or not unrar:
        pytest.skip("RAR and UnRAR executables are required")
    puncher = SparsePuncher()
    if not puncher.is_sparse_supported(tmp_path):
        pytest.skip("filesystem does not support sparse files")

    # Repetition creates genuine compressed payloads with enough incompressible
    # bytes to leave several fully aligned allocation units to reclaim.
    originals = [os.urandom(512 * 1024) * 3 for _ in range(2)]
    inputs = [tmp_path / "first.bin", tmp_path / "second.bin"]
    for path, payload in zip(inputs, originals):
        path.write_bytes(payload)
    archive = tmp_path / "example.rar"
    subprocess.run([rar, "a", "-idq", "-ma5", "-m3", "-ep", str(archive),
                    *(str(path) for path in inputs)], check=True)
    with archive.open("rb") as source:
        members = parse_rar5_entries(source)
    assert [m.name for m in members] == [p.name for p in inputs]
    assert all(not m.solid and 0 < m.packed_size < m.unpacked_size for m in members)

    def decode(member):
        result = subprocess.run([unrar, "p", "-inul", "-p-", "--", str(archive), member.name],
                                check=True, capture_output=True)
        return hashlib.sha256(result.stdout).digest()

    # Complete and verify the first member before discarding any source bytes.
    assert decode(members[0]) == hashlib.sha256(originals[0]).digest()
    try:
        with archive.open("r+b") as source:
            puncher.mark_as_sparse(source)
            before = sum(length for _, length in puncher.get_allocated_ranges(source))
            reclaimed = puncher.punch_hole(source, members[0].payload_offset, members[0].packed_size)
            source.flush()
            os.fsync(source.fileno())
            after = sum(length for _, length in puncher.get_allocated_ranges(source))
    except SparseError as exc:
        pytest.skip("sparse range operations unavailable: " + str(exc))
    assert reclaimed >= 65536
    assert after < before

    # A new decoder process still finds and verifies the next independent file.
    assert decode(members[1]) == hashlib.sha256(originals[1]).digest()
