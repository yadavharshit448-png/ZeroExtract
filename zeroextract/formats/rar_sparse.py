"""RAR listing, verified RAR4 Store recovery and full-space external decoding."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading
from typing import Any, BinaryIO, Callable, Dict, Generator, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple
import zlib

from zeroextract.formats.external import (
    SolidDecoder,
    check_verified_completed,
    compute_file_crc32,
    extract_to_file,
    find_decoder_on_path,
    invoke_extract_to_file,
    parse_decoder_crc32,
    validate_external_targets,
)
from zeroextract.formats import rar_store
from zeroextract.fs.sparse import SparsePuncher
from zeroextract.fs.volume_cleaner import VolumeCleaner
from zeroextract.safety.exceptions import CorruptionError, CorruptionGuard


RAR5_SIGNATURE = b"Rar!\x1a\x07\x01\x00"
RAR4_SIGNATURE = b"Rar!\x1a\x07\x00"


class RarFileEntry(NamedTuple):
    """Metadata for an entry within a RAR archive."""
    name: str
    payload_offset: int
    packed_size: int
    unpacked_size: int
    is_dir: bool
    crc32: int | None = None
    solid: bool = False


def is_rar_file(path: str | os.PathLike) -> bool:
    """Checks whether the file starts with a RAR signature (RAR5 or RAR4)."""
    try:
        with open(path, "rb") as f:
            sig = f.read(8)
            return sig.startswith(b"Rar!\x1a\x07")
    except Exception:
        return False


def _read_vint(f) -> Optional[int]:
    """Reads a variable-length integer (VINT) from a RAR5 stream."""
    res = 0
    shift = 0
    while True:
        b = f.read(1)
        if not b:
            return None
        val = b[0]
        res |= (val & 0x7F) << shift
        if not (val & 0x80):
            break
        shift += 7
        if shift > 70:
            raise CorruptionError("Malformed VINT in RAR5 header.")
    return res


def parse_rar5_entries(f) -> List[RarFileEntry]:
    """Parses all file entries and payload offsets in a RAR5 archive."""
    entries: List[RarFileEntry] = []
    f.seek(8)  # Skip 8-byte RAR5 signature
    guard = CorruptionGuard()
    solid = False

    while True:
        pos = f.tell()
        crc = f.read(4)
        if len(crc) < 4:
            break

        hdr_size = _read_vint(f)
        if hdr_size is None:
            break
        hdr_start = f.tell()
        hdr_end = hdr_start + hdr_size

        hdr_type = _read_vint(f)
        hdr_flags = _read_vint(f)

        if hdr_flags is None or hdr_type is None:
            break

        extra_size = _read_vint(f) if (hdr_flags & 0x0001) else 0
        data_size = _read_vint(f) if (hdr_flags & 0x0002) else 0

        if hdr_type == 4:  # Remaining headers are encrypted.
            return []

        if hdr_type == 1:  # Archive header
            archive_flags = _read_vint(f)
            solid = bool(archive_flags is not None and archive_flags & 0x0004)

        if hdr_type == 2:  # File header
            file_flags = _read_vint(f)
            unp_size = _read_vint(f)
            attrs = _read_vint(f)
            if file_flags is None or unp_size is None or attrs is None:
                raise CorruptionError("Truncated RAR5 file header.")
            if file_flags & 0x0002:  # mtime
                f.read(4)
            data_crc32 = None
            if file_flags & 0x0004:  # data_crc32
                crc_bytes = f.read(4)
                if len(crc_bytes) != 4:
                    raise CorruptionError("Truncated RAR5 member checksum.")
                data_crc32 = int.from_bytes(crc_bytes, "little")
            comp_info = _read_vint(f)
            host_os = _read_vint(f)
            name_len = _read_vint(f)
            if comp_info is None or host_os is None or name_len is None:
                raise CorruptionError("Truncated RAR5 file metadata.")
            name_bytes = f.read(name_len)
            if len(name_bytes) < name_len:
                raise CorruptionError("Truncated RAR5 member name.")
            raw_name = name_bytes.decode("utf-8", errors="replace")
            # Strip absolute prefixes or traversal components
            clean_name = raw_name.replace("/", os.sep).replace("\\", os.sep)
            if clean_name.startswith(os.sep) or (len(clean_name) > 1 and clean_name[1] == ":"):
                clean_name = clean_name.lstrip(os.sep).split(":", 1)[-1].lstrip(os.sep)
            if ".." in Path(clean_name).parts:
                f.seek(hdr_end + (data_size or 0))
                continue
            is_dir = bool(file_flags & 0x0001)

            payload_offset = hdr_end
            entries.append(
                RarFileEntry(
                    name=clean_name,
                    payload_offset=payload_offset,
                    packed_size=data_size or 0,
                    unpacked_size=unp_size or 0,
                    is_dir=is_dir,
                    crc32=data_crc32,
                    solid=solid,
                )
            )

        f.seek(hdr_end + (data_size or 0))

    return entries


class RarSparseExtractor:
    """Extracts RAR archives in-place with real-time NTFS sparse hole-punching."""

    def __init__(
        self,
        archive_path: str | os.PathLike,
        volumes: Optional[Sequence[str | os.PathLike]] = None,
    ) -> None:
        self.archive_path = Path(archive_path).resolve()
        if not self.archive_path.exists():
            raise FileNotFoundError(f"Archive not found: {self.archive_path}")

        if volumes:
            self.volumes = [Path(v).resolve() for v in volumes]
        else:
            self.volumes = [self.archive_path]
        self.is_multi_volume = len(self.volumes) > 1

        self._unrar_bin = None
        self.puncher = SparsePuncher()
        self.volume_cleaner = VolumeCleaner()

    @property
    def unrar_bin(self):
        if self._unrar_bin is None:
            self._unrar_bin = self._find_unrar()
        return self._unrar_bin

    def _find_unrar(self) -> str:
        """Finds UnRAR.exe or compatible extraction utility."""
        standard_paths = [
            r"C:\Program Files\WinRAR\UnRAR.exe",
            r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
        ]
        for p in standard_paths:
            if os.path.isfile(p):
                return p

        which = find_decoder_on_path("unrar", "UnRAR")
        if which:
            return which

        raise RuntimeError(
            "No RAR extraction tool found. Please ensure WinRAR / UnRAR is installed."
        )

    @staticmethod
    def _sanitize_entry_name(raw_name: str) -> Optional[str]:
        """Normalizes archive member path and rejects traversal components."""
        clean_name = raw_name.replace("/", os.sep).replace("\\", os.sep)
        if clean_name.startswith(os.sep) or (len(clean_name) > 1 and clean_name[1] == ":"):
            clean_name = clean_name.lstrip(os.sep).split(":", 1)[-1].lstrip(os.sep)
        if not clean_name or ".." in Path(clean_name).parts:
            return None
        return clean_name

    def get_entries(self, password: Optional[str] = None) -> List[RarFileEntry]:
        """Parses and returns all file entries with their byte offsets."""
        if not self.is_multi_volume:
            with self.archive_path.open("rb") as f:
                sig = f.read(8)
                if sig.startswith(RAR5_SIGNATURE):
                    entries = parse_rar5_entries(f)
                    if entries:
                        return entries
                elif not sig.startswith(RAR4_SIGNATURE):
                    raise CorruptionError(f"Unsupported or invalid RAR signature: {sig!r}")

        return self._list_entries_via_unrar_lt(password=password) or self._list_entries_via_unrar(password=password)

    def _list_entries_via_unrar_lt(self, password: Optional[str] = None) -> List[RarFileEntry]:
        """Lists entries with sizes and types via `unrar lt` across all volumes."""
        pwd_flag = f"-p{password}" if password is not None else "-p-"
        cmd = [self.unrar_bin, "lt", "-scf", pwd_flag]
        if self.is_multi_volume:
            cmd.append("-v")
        cmd.extend(["--", str(self.archive_path)])
        try:
            out = subprocess.check_output(
                cmd, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL
            )
        except Exception:
            return []

        entries: List[RarFileEntry] = []
        current_name: Optional[str] = None
        current_type = ""
        current_size = -1
        current_packed = 0
        current_crc = None
        current_ratio = ""
        solid = False
        pending: RarFileEntry | None = None

        def _flush() -> None:
            nonlocal pending
            if current_name is None:
                return
            clean = self._sanitize_entry_name(current_name)
            if clean is None:
                return
            is_dir = current_type.lower() == "directory"
            entry = RarFileEntry(
                name=clean,
                payload_offset=0,
                packed_size=current_packed,
                unpacked_size=0 if is_dir else current_size,
                is_dir=is_dir,
                crc32=current_crc,
                solid=solid,
            )
            if current_ratio.startswith("<"):
                if pending is None or (pending.name, pending.unpacked_size) != (entry.name, entry.unpacked_size):
                    raise CorruptionError(f"Incomplete split RAR member: {entry.name}")
                entry = entry._replace(packed_size=pending.packed_size + entry.packed_size)
            elif pending is not None:
                raise CorruptionError(f"Incomplete split RAR member: {pending.name}")

            if current_ratio.endswith(">"):
                pending = entry
            else:
                pending = None
                entries.append(entry)

        for raw_line in out.splitlines():
            if not raw_line.strip():
                _flush()
                current_name = None
                current_type = ""
                current_size = -1
                current_packed = 0
                current_crc = None
                current_ratio = ""
                continue
            if ":" not in raw_line:
                continue
            key, val = raw_line.split(":", 1)
            key = key.strip().lower()
            val = val.removeprefix(" ") if key == "name" else val.strip()
            if key == "details":
                solid = "solid" in (field.strip().lower() for field in val.split(","))
            elif key == "name":
                _flush()
                current_name = val
                current_type = ""
                current_size = -1
                current_packed = 0
                current_crc = None
                current_ratio = ""
            elif key == "type":
                current_type = val
            elif key == "size":
                try:
                    current_size = int(val)
                except ValueError:
                    current_size = -1
            elif key == "packed size":
                try:
                    current_packed = int(val)
                except ValueError:
                    current_packed = 0
            elif key == "crc32":
                current_crc = parse_decoder_crc32(val)
            elif key == "ratio":
                current_ratio = val

        _flush()
        if pending is not None:
            raise CorruptionError(f"Incomplete split RAR member: {pending.name}")
        return entries

    def _list_entries_via_unrar(self, password: Optional[str] = None) -> List[RarFileEntry]:
        """Fall back to parsing entries via unrar vb."""
        pwd_flag = f"-p{password}" if password is not None else "-p-"
        cmd = [self.unrar_bin, "vb", "-scf", pwd_flag, "--", str(self.archive_path)]
        try:
            out = subprocess.check_output(cmd, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as exc:
            if exc.returncode == 10:  # No files to list.
                return []
            if exc.returncode == 11:
                raise CorruptionError("UnRAR could not list the archive. Check the archive password.") from None
            raise CorruptionError(f"UnRAR could not list the archive (exit code {exc.returncode}).") from None
        entries = []
        for line in out.splitlines():
            if line:
                clean = self._sanitize_entry_name(line)
                if clean:
                    entries.append(RarFileEntry(name=clean, payload_offset=0, packed_size=0, unpacked_size=-1, is_dir=False))
        return entries

    def extract(
        self,
        output_dir: str | os.PathLike,
        progress_cb: Optional[Callable[[str, int, int, int], None]] = None,
        enable_sparse_punch: bool = True,
        password: Optional[str] = None,
        on_space_saved: Optional[Callable[[int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_member_extracted: Optional[Callable[[str], None]] = None,
        on_volume_done: Optional[Callable[[str, int], None]] = None,
        completed_members: Optional[Mapping[str, Any] | set[str]] = None,
        on_member_committed: Optional[Callable[[str, int, int], None]] = None,
        reclaim_staging: Optional[Iterable[str | os.PathLike]] = None,
        on_member_staging: Optional[Callable[[Path], None]] = None,
    ) -> int:
        """Extracts all files via external decoder with source retention and verified resume."""
        out_dir = Path(output_dir).resolve()

        if self.is_multi_volume and password is None and enable_sparse_punch:
            try:
                return rar_store.run_store(
                    self.volumes, out_dir, rar_store.sidecar(self.archive_path),
                    progress=progress_cb, cancel=cancel_event, saved=on_space_saved,
                    volume_done=on_volume_done,
                )
            except rar_store.ExternalDecoderRequired:
                pass

        entries = self.get_entries(password=password)
        total_unpacked = sum(e.unpacked_size for e in entries)
        total_packed = sum(e.packed_size for e in entries)

        if not entries or any(e.unpacked_size < 0 for e in entries):
            raise ValueError("Cannot establish unpacked size for external RAR decoder")

        validate_external_targets(entries, out_dir, rar_store.target_for)

        verified_skip: set[str] = set()
        remaining_unpacked = 0
        for entry in entries:
            target = rar_store.target_for(out_dir, entry.name)
            if check_verified_completed(
                entry.name,
                target,
                entry.unpacked_size,
                completed_members,
                is_dir=entry.is_dir,
            ):
                verified_skip.add(entry.name)
            elif not entry.is_dir:
                if target.exists():
                    raise FileExistsError(target)
                remaining_unpacked += entry.unpacked_size

        out_dir.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(out_dir).free < remaining_unpacked:
            raise OSError(28, f"External RAR decoding needs {remaining_unpacked} output bytes")

        pwd_flag = f"-p{password}" if password is not None else "-p-"
        file_entries = [entry for entry in entries if not entry.is_dir]
        command = None
        if (not completed_members and not reclaim_staging and len(file_entries) > 1
                and any(entry.solid for entry in file_entries)
                and all(entry.crc32 is not None for entry in file_entries)):
            command = [self.unrar_bin, "p", "-inul", pwd_flag, "--", str(self.archive_path)]
        bytes_done = 0
        files_extracted = 0

        with SolidDecoder(command, len(file_entries), cancel_event) as batch:
            for entry in entries:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Extraction cancelled by user.")

                target = rar_store.target_for(out_dir, entry.name)
                if entry.is_dir:
                    target.mkdir(parents=True, exist_ok=True)
                    continue

                bytes_done += entry.unpacked_size
                files_extracted += 1
                if entry.name in verified_skip:
                    if progress_cb:
                        progress_cb(entry.name, bytes_done, total_unpacked, total_packed)
                    continue

                crc_val = batch.try_extract(
                    target, entry.unpacked_size, entry.crc32,
                    reclaim_staging_paths=reclaim_staging, on_staging=on_member_staging,
                )
                if crc_val is None:
                    cmd = [self.unrar_bin, "p", "-inul", pwd_flag, "--", str(self.archive_path), entry.name]
                    crc_val = invoke_extract_to_file(
                        extract_to_file, cmd, target, entry.unpacked_size, cancel_event,
                        reclaim_staging_paths=reclaim_staging, on_staging=on_member_staging,
                    )
                if crc_val is None and target.exists():
                    crc_val = compute_file_crc32(target)
                if on_member_committed:
                    on_member_committed(entry.name, entry.unpacked_size, int(crc_val or 0))
                if progress_cb:
                    progress_cb(entry.name, bytes_done, total_unpacked, total_packed)
                if on_member_extracted:
                    on_member_extracted(entry.name)

        return files_extracted
