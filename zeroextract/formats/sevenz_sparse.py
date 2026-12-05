"""7z listing and full-space external decoding with source retention."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading
from typing import Callable, Dict, List, NamedTuple, Optional

from zeroextract.formats.external import extract_to_file
from zeroextract.formats.rar_store import target_for
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.safety.exceptions import CorruptionError

SEVENZ_SIGNATURE = b"7z\xbc\xaf\x27\x1c"
SEVENZ_HEADER_SIZE = 32


class SevenZFileEntry(NamedTuple):
    """Metadata for an entry within a 7z archive."""

    name: str
    size: int
    packed_size: int
    offset: int
    is_dir: bool
    encrypted: bool = False
    block_index: int = -1


def is_7z_file(path: str | os.PathLike) -> bool:
    """Checks whether the file starts with the 6-byte 7z magic signature."""
    try:
        with open(path, "rb") as f:
            return f.read(6) == SEVENZ_SIGNATURE
    except OSError:
        return False


def _sanitize_7z_member_name(raw_name: str) -> Optional[str]:
    """Normalizes a 7z member path and rejects path traversal attempts."""
    clean = raw_name.replace("/", os.sep).replace("\\", os.sep)
    if clean.startswith(os.sep) or (len(clean) > 1 and clean[1] == ":"):
        clean = clean.lstrip(os.sep).split(":", 1)[-1].lstrip(os.sep)
    if not clean or ".." in Path(clean).parts:
        return None
    return clean


def _parse_int(value: str, default: int = 0) -> int:
    """Parses an integer field from 7z -slt output, returning default on empty/invalid."""
    value = value.strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def parse_7z_slt_output(output: str) -> List[SevenZFileEntry]:
    """Parses `7z l -slt` technical listing stdout into SevenZFileEntry objects."""
    entries: List[SevenZFileEntry] = []
    # Technical listing separates archive header and each member by blank lines after '----------'
    marker_idx = output.find("----------")
    body = output[marker_idx + len("----------"):] if marker_idx != -1 else output

    stanzas = [s.strip() for s in body.strip().split("\n\n") if s.strip()]
    if not stanzas and body.strip():
        stanzas = [s.strip() for s in body.strip().split("\r\n\r\n") if s.strip()]

    for stanza in stanzas:
        fields: Dict[str, str] = {}
        for line in stanza.splitlines():
            if " = " in line:
                k, v = line.split(" = ", 1)
                fields[k.strip()] = v.strip()

        raw_path = fields.get("Path")
        if not raw_path:
            continue
        clean_name = _sanitize_7z_member_name(raw_path)
        if clean_name is None:
            continue

        folder_attr = fields.get("Folder", "")
        attrs = fields.get("Attributes", "")
        is_dir = folder_attr == "+" or attrs.startswith("D")

        size = _parse_int(fields.get("Size", ""), -1)
        packed_size = _parse_int(fields.get("Packed Size", "0"))
        offset = _parse_int(fields.get("Offset", "0"))
        block_index = _parse_int(fields.get("Block", "-1"), default=-1)
        encrypted = fields.get("Encrypted", "-") == "+"

        entries.append(
            SevenZFileEntry(
                name=clean_name,
                size=size,
                packed_size=packed_size,
                offset=offset,
                is_dir=is_dir,
                encrypted=encrypted,
                block_index=block_index,
            )
        )

    return entries


class SevenZSparseExtractor:
    """Extracts 7z archives in-place with real-time sparse hole-punching."""

    def __init__(self, archive_path: str | os.PathLike, sevenz_bin: Optional[str] = None) -> None:
        self.archive_path = Path(archive_path).resolve()
        if not self.archive_path.exists():
            raise FileNotFoundError(f"Archive not found: {self.archive_path}")

        self.sevenz_bin = sevenz_bin or self._find_7z()
        self.puncher = SparsePuncher()

    def _find_7z(self) -> str:
        """Finds 7z.exe, 7z, 7zz, or 7za executable."""
        standard_paths = [
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
        ]
        for p in standard_paths:
            if os.path.isfile(p):
                return p

        which = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
        if which:
            return which

        raise RuntimeError(
            "No 7-Zip extraction tool found. Please ensure 7-Zip (7z/7zz/7za) is installed."
        )

    def _read_pack_end_offset(self) -> int:
        """Reads the 32-byte 7z signature header to determine where packed streams end."""
        with open(self.archive_path, "rb") as f:
            hdr = f.read(SEVENZ_HEADER_SIZE)
            if len(hdr) < SEVENZ_HEADER_SIZE or hdr[:6] != SEVENZ_SIGNATURE:
                raise CorruptionError("Invalid 7z archive signature header.")
            next_header_offset = struct.unpack_from("<Q", hdr, 12)[0]
            return SEVENZ_HEADER_SIZE + next_header_offset

    def get_entries(self, password: Optional[str] = None) -> List[SevenZFileEntry]:
        """Lists all entries in the 7z archive via `7z l -slt`."""
        pwd_arg = f"-p{password}" if password is not None else "-p"
        cmd = [self.sevenz_bin, "l", "-slt", pwd_arg, str(self.archive_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            if "Wrong password" in err or "encrypted" in err.lower():
                raise PermissionError(f"Incorrect or missing password for 7z archive: {err}")
            raise CorruptionError(f"7z listing failed: {err}")
        return parse_7z_slt_output(res.stdout)

    def extract(
        self,
        output_dir: str | os.PathLike,
        progress_cb: Optional[Callable[[str, int, int, int], None]] = None,
        enable_sparse_punch: bool = True,
        password: Optional[str] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_member_extracted: Optional[Callable[[str], None]] = None,
    ) -> int:
        """Extracts all files and punches sparse holes into completed pack blocks.

        Args:
            output_dir: Destination directory.
            progress_cb: Callback (filename, bytes_extracted, total_unpacked, total_packed).
            enable_sparse_punch: Whether to punch sparse holes in the source archive.
            password: Optional archive password.
            on_space_saved: Callback invoked with delta bytes punched/freed.
            cancel_event: Optional threading.Event to safely abort extraction.
            on_member_extracted: Callback invoked with each completed member name.

        Returns:
            Number of files extracted.
        """
        out_dir = Path(output_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        entries = self.get_entries(password=password)
        file_entries = [e for e in entries if not e.is_dir]
        total_unpacked = sum(e.size for e in file_entries)
        total_packed = sum(e.packed_size for e in file_entries)

        if not entries or any(e.size < 0 for e in file_entries):
            raise ValueError("Cannot establish unpacked size for external 7z decoder")
        if shutil.disk_usage(out_dir).free < total_unpacked:
            raise OSError(28, f"External 7z decoding needs {total_unpacked} output bytes")

        pwd_arg = f"-p{password}" if password is not None else "-p"
        done = 0
        for entry in entries:
            dest = target_for(out_dir, entry.name)
            if entry.is_dir:
                dest.mkdir(parents=True, exist_ok=True)
                continue
            cmd = [self.sevenz_bin, "x", "-so", "-spd", pwd_arg, "--",
                   str(self.archive_path), entry.name]
            extract_to_file(cmd, dest, entry.size, cancel_event)
            done += entry.size
            if progress_cb:
                progress_cb(entry.name, done, total_unpacked, total_packed)
            if on_member_extracted:
                on_member_extracted(entry.name)
        return len(file_entries)


__all__ = [
    "SEVENZ_SIGNATURE",
    "SevenZFileEntry",
    "SevenZSparseExtractor",
    "is_7z_file",
    "parse_7z_slt_output",
]
