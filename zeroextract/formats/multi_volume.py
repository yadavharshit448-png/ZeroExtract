"""Multi-volume archive sequence discovery, transparent boundary streaming, and progressive unlinking.

Handles Split ZIP (.z01/.z02/.zip, .zip.001), RAR (.part01.rar, .r00),
7-Zip (.7z.001), and generic (.001) multi-volume archives.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
import errno
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import threading
from typing import Any, Callable, Optional
import zipfile
import zlib

from zeroextract.formats.zip_reverse import (
    SIG_LFH,
    STRUCT_LFH,
    CorruptArchiveError,
    ChecksumError as ZipChecksumError,
    PathTraversalError,
    ZipReverseExtractor,
    _sanitize_path,
)
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.fs.volume_cleaner import VolumeCleanError, VolumeCleaner
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import durable_replace, sync_parent, sync_file
from zeroextract.safety.paths import collision_key

logger = logging.getLogger(__name__)

RAR_STORE_JOURNAL_SUFFIX = ".rar-store-journal.json"
ZIP_JOURNAL_SUFFIX = ".zip-multi-journal.json"



@dataclass
class VolumeInfo:
    """Metadata representing a single volume within a multi-volume sequence."""

    index: int
    path: str
    size: int
    start_offset: int

    @property
    def end_offset(self) -> int:
        return self.start_offset + self.size


class MultiVolumeStreamReader(io.RawIOBase):
    """Seekable/readable binary stream abstracting multiple volume files as a continuous stream.

    Transparently handles reads spanning volume boundaries while maintaining at most
    one open OS file handle to prevent Windows file locking contention (WinError 32).
    """

    def __init__(self, volumes: list[VolumeInfo]) -> None:
        super().__init__()
        if not volumes:
            raise ValueError("volumes list cannot be empty")
        self._volumes = volumes
        self._offsets: list[int] = [0]
        for v in self._volumes:
            self._offsets.append(self._offsets[-1] + v.size)
        self._total_size = self._offsets[-1]
        self._pos = 0
        self._current_handle: Optional[io.BufferedReader] = None
        self._current_vol_idx: Optional[int] = None
        self._unlinked_indices: set[int] = set()

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def writable(self) -> bool:
        return False

    def tell(self) -> int:
        return self._pos

    @property
    def total_size(self) -> int:
        return self._total_size

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new_pos = offset
        elif whence == io.SEEK_CUR:
            new_pos = self._pos + offset
        elif whence == io.SEEK_END:
            new_pos = self._total_size + offset
        else:
            raise ValueError(f"Invalid whence argument: {whence}")

        if new_pos < 0:
            raise ValueError(f"Negative seek position: {new_pos}")
        self._pos = new_pos
        return self._pos

    def _locate_volume(self, pos: int) -> tuple[int, int]:
        """Maps a global byte offset to (volume_index, internal_volume_offset)."""
        if pos >= self._total_size:
            return len(self._volumes), 0
        idx = bisect.bisect_right(self._offsets, pos) - 1
        return idx, pos - self._offsets[idx]

    def _get_handle(self, vol_idx: int) -> io.BufferedReader:
        if vol_idx in self._unlinked_indices:
            raise VolumeCleanError(
                f"Volume {vol_idx} ({self._volumes[vol_idx].path}) has been unlinked "
                "to reclaim disk space and can no longer be accessed."
            )
        if self._current_vol_idx == vol_idx and self._current_handle is not None:
            return self._current_handle

        self._close_handle()
        self._current_handle = open(self._volumes[vol_idx].path, "rb")
        self._current_vol_idx = vol_idx
        return self._current_handle

    def _close_handle(self) -> None:
        if self._current_handle is not None:
            try:
                self._current_handle.close()
            finally:
                self._current_handle = None
                self._current_vol_idx = None

    def close_volume(self, vol_idx: int) -> None:
        """Explicitly closes handle for a volume and marks it unlinked."""
        if self._current_vol_idx == vol_idx:
            self._close_handle()
        self._unlinked_indices.add(vol_idx)

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self._total_size - self._pos
        if self._pos >= self._total_size or size <= 0:
            return b""

        bytes_to_read = min(size, self._total_size - self._pos)
        chunks: list[bytes] = []

        while bytes_to_read > 0 and self._pos < self._total_size:
            vol_idx, internal_offset = self._locate_volume(self._pos)
            if vol_idx >= len(self._volumes):
                break
            vol_size = self._volumes[vol_idx].size
            chunk_len = min(bytes_to_read, vol_size - internal_offset)

            handle = self._get_handle(vol_idx)
            handle.seek(internal_offset)
            data = handle.read(chunk_len)
            if not data:
                break
            chunks.append(data)
            self._pos += len(data)
            bytes_to_read -= len(data)

        return b"".join(chunks)

    def close(self) -> None:
        self._close_handle()
        super().close()


def _parse_zip64_lfh_sizes(extra_bytes: bytes, uncomp_size: int, comp_size: int) -> tuple[int, int]:
    """Resolves 64-bit sizes from a Local File Header ZIP64 extra field (0x0001)."""
    idx = 0
    while idx + 4 <= len(extra_bytes):
        header_id, data_len = struct.unpack_from("<HH", extra_bytes, idx)
        idx += 4
        if header_id == 0x0001:
            ptr = idx
            end_ptr = min(idx + data_len, len(extra_bytes))
            if uncomp_size == 0xFFFFFFFF and ptr + 8 <= end_ptr:
                uncomp_size = struct.unpack_from("<Q", extra_bytes, ptr)[0]
                ptr += 8
            if comp_size == 0xFFFFFFFF and ptr + 8 <= end_ptr:
                comp_size = struct.unpack_from("<Q", extra_bytes, ptr)[0]
                ptr += 8
            break
        idx += data_len
    return uncomp_size, comp_size


class MultiVolumeStreamer:
    """Multi-volume archive sequence coordinator and progressive cleaner."""

    def __init__(
        self,
        first_volume_path: str | os.PathLike | None = None,
        cleaner: VolumeCleaner | None = None,
    ) -> None:
        self.first_volume_path = os.fspath(first_volume_path) if first_volume_path is not None else None
        self.cleaner = cleaner or VolumeCleaner()
        self.volumes: list[VolumeInfo] = []
        self._reader: Optional[MultiVolumeStreamReader] = None

    def _parse_part_index(self, path_str: str) -> tuple[str, int]:
        """Parses base name and volume index for any supported split volume filename."""
        name = os.path.basename(path_str)

        m_rar = re.match(r"^(.*?)\.part(\d+)\.rar$", name, re.IGNORECASE)
        if m_rar:
            return m_rar.group(1), int(m_rar.group(2))

        m_7z = re.match(r"^(.*?)\.7z\.(\d+)$", name, re.IGNORECASE)
        if m_7z:
            return m_7z.group(1), int(m_7z.group(2))

        m_zip_num = re.match(r"^(.*?)\.zip\.(\d+)$", name, re.IGNORECASE)
        if m_zip_num:
            return m_zip_num.group(1), int(m_zip_num.group(2))

        m_z = re.match(r"^(.*?)\.z(\d{2,})$", name, re.IGNORECASE)
        if m_z:
            return m_z.group(1), int(m_z.group(2))

        m_zip = re.match(r"^(.*?)\.zip$", name, re.IGNORECASE)
        if m_zip:
            # Final PKWARE volume
            return m_zip.group(1), 999999999

        m_r = re.match(r"^(.*?)\.r(\d{2,})$", name, re.IGNORECASE)
        if m_r:
            return m_r.group(1), int(m_r.group(2)) + 1

        m_old_rar = re.match(r"^(.*?)\.rar$", name, re.IGNORECASE)
        if m_old_rar:
            return m_old_rar.group(1), 0

        m_gen = re.match(r"^(.*?)\.(\d{3,})$", name)
        if m_gen:
            return m_gen.group(1), int(m_gen.group(2))

        return name, 1

    def validate_volume_sequence(self, volume_paths: list[str]) -> bool:
        """Validates that a list of volume paths is strictly ordered and contiguous.

        Raises:
            ValueError: If volume paths are scrambled, out of order, or have gaps.
        """
        if not volume_paths:
            raise ValueError("volume_paths cannot be empty")

        parsed = []
        for p in volume_paths:
            base, idx = self._parse_part_index(p)
            parsed.append((base, idx, p))

        bases = {b.lower() for b, _, _ in parsed}
        if len(bases) > 1:
            raise ValueError(f"Mismatched volume bases in sequence: {bases}")

        for i in range(len(parsed) - 1):
            curr_idx = parsed[i][1]
            next_idx = parsed[i + 1][1]
            if curr_idx >= next_idx:
                raise ValueError(
                    f"Out-of-order volumes detected: '{parsed[i][2]}' (index {curr_idx}) "
                    f"precedes '{parsed[i + 1][2]}' (index {next_idx})"
                )

        for i in range(len(parsed) - 1):
            curr_idx = parsed[i][1]
            next_idx = parsed[i + 1][1]
            if next_idx != 999999999 and next_idx != curr_idx + 1:
                raise ValueError(
                    f"Gap detected in volume sequence between '{parsed[i][2]}' and '{parsed[i + 1][2]}'"
                )

        return True

    def discover_volumes(self, path: str | os.PathLike | None = None) -> list[str]:
        """Discovers all volumes in sequence given any member of the split archive set."""
        target = path or self.first_volume_path
        if target is None:
            raise ValueError("Archive volume path must be provided")

        vol_path = Path(target).resolve()
        if not vol_path.exists():
            raise FileNotFoundError(f"Archive volume not found: '{vol_path}'")

        parent = vol_path.parent
        name = vol_path.name

        m_rar = re.match(r"^(.*?)\.part(\d+)\.rar$", name, re.IGNORECASE)
        m_7z = re.match(r"^(.*?)\.7z\.(\d+)$", name, re.IGNORECASE)
        m_zip_num = re.match(r"^(.*?)\.zip\.(\d+)$", name, re.IGNORECASE)
        m_z = re.match(r"^(.*?)\.z(\d{2,})$", name, re.IGNORECASE)
        m_zip = re.match(r"^(.*?)\.zip$", name, re.IGNORECASE)
        m_r = re.match(r"^(.*?)\.r(\d{2,})$", name, re.IGNORECASE)
        m_old_rar = re.match(r"^(.*?)\.rar$", name, re.IGNORECASE)
        m_gen = re.match(r"^(.*?)\.(\d{3,})$", name)

        if m_rar:
            base = m_rar.group(1)
            pat = re.compile(rf"^{re.escape(base)}\.part(\d+)\.rar$", re.IGNORECASE)
            return self._collect_numbered_volumes(parent, pat, base)

        if m_7z:
            base = m_7z.group(1)
            pat = re.compile(rf"^{re.escape(base)}\.7z\.(\d+)$", re.IGNORECASE)
            return self._collect_numbered_volumes(parent, pat, base)

        if m_zip_num:
            base = m_zip_num.group(1)
            pat = re.compile(rf"^{re.escape(base)}\.zip\.(\d+)$", re.IGNORECASE)
            return self._collect_numbered_volumes(parent, pat, base)

        if m_z or m_zip:
            base = m_z.group(1) if m_z else m_zip.group(1)
            z01 = parent / f"{base}.z01"
            if z01.exists() or m_z:
                pat_z = re.compile(rf"^{re.escape(base)}\.z(\d{{2,}})$", re.IGNORECASE)
                z_items: list[tuple[int, str]] = []
                for f in parent.iterdir():
                    fm = pat_z.match(f.name)
                    if fm:
                        z_items.append((int(fm.group(1)), str(f)))
                z_items.sort(key=lambda x: x[0])
                self._validate_contiguous(z_items, base, start_idx=1)
                result = [f for _, f in z_items]
                zip_file = parent / f"{base}.zip"
                if not zip_file.exists():
                    raise FileNotFoundError(f"Missing final split volume: {zip_file}")
                result.append(str(zip_file))
                return result

        if m_r or m_old_rar:
            base = m_r.group(1) if m_r else m_old_rar.group(1)
            r00 = parent / f"{base}.r00"
            if r00.exists() or m_r:
                result = []
                rar_file = parent / f"{base}.rar"
                if rar_file.exists():
                    result.append(str(rar_file))
                pat_r = re.compile(rf"^{re.escape(base)}\.r(\d{{2,}})$", re.IGNORECASE)
                r_items: list[tuple[int, str]] = []
                for f in parent.iterdir():
                    fm = pat_r.match(f.name)
                    if fm:
                        r_items.append((int(fm.group(1)), str(f)))
                r_items.sort(key=lambda x: x[0])
                self._validate_contiguous(r_items, base, start_idx=0)
                result.extend([f for _, f in r_items])
                return result

        if m_gen:
            base = m_gen.group(1)
            pat = re.compile(rf"^{re.escape(base)}\.(\d{{3,}})$")
            return self._collect_numbered_volumes(parent, pat, base)

        return [str(vol_path)]

    def _collect_numbered_volumes(
        self, parent: Path, pattern: re.Pattern, base_name: str
    ) -> list[str]:
        items: list[tuple[int, str]] = []
        for f in parent.iterdir():
            m = pattern.match(f.name)
            if m:
                items.append((int(m.group(1)), str(f)))
        items.sort(key=lambda x: x[0])
        self._validate_contiguous(items, base_name, start_idx=1)
        return [f for _, f in items]

    def _validate_contiguous(
        self, items: list[tuple[int, str]], base_name: str, start_idx: int = 1
    ) -> None:
        if not items:
            return
        if items[0][0] != start_idx:
            raise FileNotFoundError(
                f"Missing initial volume for sequence '{base_name}': expected index {start_idx}, found {items[0][0]}"
            )
        for i in range(len(items) - 1):
            curr_idx = items[i][0]
            next_idx = items[i + 1][0]
            if next_idx != curr_idx + 1:
                raise FileNotFoundError(
                    f"Gap detected in split volumes for '{base_name}': missing volume {curr_idx + 1} between {curr_idx} and {next_idx}"
                )

    def open_stream(self, path: str | os.PathLike | None = None) -> MultiVolumeStreamReader:
        """Initializes and returns a seekable/readable stream over the concatenated volumes."""
        target = path or self.first_volume_path
        paths = self.discover_volumes(target)
        self.volumes = []
        cumulative_offset = 0
        for idx, p in enumerate(paths):
            sz = os.path.getsize(p)
            v_info = VolumeInfo(index=idx, path=p, size=sz, start_offset=cumulative_offset)
            self.volumes.append(v_info)
            cumulative_offset += sz

        self._reader = MultiVolumeStreamReader(self.volumes)
        return self._reader

    def inspect_zip_plan(
        self,
        output_dir: str | os.PathLike | None = None,
        *,
        cushion: int = 0,
        verify_streams: bool = True,
        check_output_collisions: bool = True,
        journal_path: str | os.PathLike | None = None,
        keep_archive: bool = False,
    ) -> dict[str, Any]:
        """Validates multipart ZIP layout, Central Directory dependency map, and disk budget without mutating files."""
        from zeroextract.formats import rar_store

        target = self.first_volume_path
        if target is None and journal_path is None:
            raise ValueError("Archive volume path must be provided")

        if journal_path is not None:
            j_raw = Path(journal_path)
        else:
            t_path = Path(target)
            j_raw = t_path if t_path.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(t_path)
        journal_p = j_raw.parent.resolve() / j_raw.name
        resume = journal_p.exists()

        if journal_p.is_symlink():
            raise CorruptionError(f"Restart journal cannot be a symlink: {journal_p}")

        reconciled_publishing: str | None = None
        if keep_archive and resume:
            raise CorruptionError("Resume the existing in-place extraction to finish this archive.")
        if resume:
            state = rar_store.load_manifest(journal_p)
            if state.get("version") != 1 or state.get("format") != "multipart_zip":
                raise CorruptionError("Invalid multipart ZIP restart journal")
            if output_dir is not None:
                out_path = Path(output_dir).resolve()
                if Path(state["root"]) != out_path:
                    raise CorruptionError(f"Use the original destination {state['root']}")
            else:
                out_path = Path(state["root"]).resolve()

            self._validate_zip_root(out_path, [], journal_p)
            unlink_intent = set(state.get("unlink_intent", []))
            completed_set = set(state.get("completed_members", []))
            publishing = state.get("publishing")
            volumes: list[VolumeInfo] = []
            raw_vols = state["volumes"]
            members = state["members"]

            vol_dependent_members: dict[int, set[str]] = {i: set() for i in range(len(raw_vols))}
            for m in members:
                for v_i in range(max(0, m["first_vol"]), min(len(raw_vols), m["last_vol"] + 1)):
                    vol_dependent_members[v_i].add(m["filename"])

            for idx, (name, expected_id, start_off, vsize) in enumerate(raw_vols):
                vpath = journal_p.parent / name
                if (
                    vpath.parent != journal_p.parent
                    or Path(name).name != name
                    or vpath.is_symlink()
                    or vpath.resolve() != vpath
                ):
                    raise CorruptionError(f"Invalid volume entry in multipart ZIP journal: {name}")
                if vpath.exists():
                    if vpath.stat().st_nlink != 1 or rar_store.identity(vpath) != expected_id:
                        raise CorruptionError(f"Volume replaced or resized: {name}")
                else:
                    if idx not in unlink_intent or not vol_dependent_members[idx].issubset(completed_set):
                        raise FileNotFoundError(f"Missing volume before completion: {name}")
                volumes.append(VolumeInfo(index=idx, path=str(vpath), size=vsize, start_offset=start_off))

            self.volumes = volumes
            self._validate_zip_root(out_path, volumes, journal_p)

            # Verify completed and uncompleted output paths
            seen_out: set[str] = {collision_key(Path(v.path)) for v in volumes} | {collision_key(journal_p)}
            for m in members:
                dest = _sanitize_path(m["filename"], out_path)
                stage = dest.with_name(dest.name + ".unpack_part")
                seen_out.add(collision_key(dest))
                seen_out.add(collision_key(stage))
                if m["filename"] in completed_set:
                    if m["is_dir"]:
                        if not dest.is_dir():
                            raise CorruptionError(f"Completed directory missing on resume: {dest}")
                    else:
                        if not dest.exists() or dest.is_symlink() or dest.stat().st_nlink != 1:
                            raise CorruptionError(f"Completed output missing or linked on resume: {dest}")
                        if verify_streams:
                            crc = 0
                            actual = 0
                            with dest.open("rb") as f_chk:
                                while blk := f_chk.read(1024 * 1024):
                                    crc = zlib.crc32(blk, crc)
                                    actual += len(blk)
                            if actual != m["uncompressed_size"] or (crc & 0xFFFFFFFF) != m["crc32"]:
                                raise CorruptionError(f"Modified partial output on resume: {dest}")
                elif publishing and m["filename"] == publishing and dest.exists():
                    if m["is_dir"]:
                        if not dest.is_dir():
                            raise CorruptionError(f"Published directory invalid on resume: {dest}")
                    else:
                        if dest.is_symlink() or not dest.is_file() or dest.stat().st_nlink != 1:
                            raise CorruptionError(f"Published output invalid or linked on resume: {dest}")
                        crc = 0
                        actual = 0
                        with dest.open("rb") as f_chk:
                            while blk := f_chk.read(1024 * 1024):
                                crc = zlib.crc32(blk, crc)
                                actual += len(blk)
                        if actual != m["uncompressed_size"] or (crc & 0xFFFFFFFF) != m["crc32"]:
                            raise CorruptionError(f"Tampered published output on resume: {dest}")
                    reconciled_publishing = publishing
                elif check_output_collisions:
                    if dest.exists() and not (m["is_dir"] and dest.is_dir()):
                        raise FileExistsError(dest)

            verified_items = [
                "HMAC multipart ZIP restart manifest",
                "Central Directory dependency map",
                "remaining volume identities & unlink intent",
            ]
            if verify_streams:
                verified_items.append("completed output sizes & CRC32s")

            safe_reclamation = True
            unsafe_reasons: list[str] = []
        else:
            if output_dir is None:
                out_path = default_output_dir(target).resolve()
            else:
                out_path = Path(output_dir).resolve()

            paths = self.discover_volumes(target)
            volumes = []
            cumulative_offset = 0
            for idx, p_str in enumerate(paths):
                vp = Path(p_str)
                if vp.is_symlink():
                    raise CorruptionError(f"Volume cannot be a symlink: {vp}")
                if not vp.is_file():
                    raise CorruptionError(f"Volume is not a regular file: {vp}")
                if vp.stat().st_nlink != 1:
                    raise CorruptionError(f"Volume has multiple hard links: {vp}")
                sz = vp.stat().st_size
                volumes.append(VolumeInfo(index=idx, path=str(vp), size=sz, start_offset=cumulative_offset))
                cumulative_offset += sz

            self.volumes = volumes
            self._validate_zip_root(out_path, volumes, journal_p)

            dest_caps = rar_store.inspect_fs_capabilities(out_path)
            journal_caps = rar_store.inspect_fs_capabilities(journal_p.parent)
            if not dest_caps["persistence_supported"]:
                raise PermissionError(dest_caps["reason"] or f"Destination '{out_path}' is not writable")

            safe_reclamation = bool(journal_caps["persistence_supported"])
            unsafe_reasons = []
            if not journal_caps["persistence_supported"]:
                unsafe_reasons.append(journal_caps["reason"] or "journal directory not writable")

            for v in volumes:
                vcaps = rar_store.inspect_fs_capabilities(Path(v.path))
                if not vcaps["persistence_supported"]:
                    safe_reclamation = False
                    unsafe_reasons.append(f"volume '{Path(v.path).name}' is not on a writable filesystem")
                    break

            reader = MultiVolumeStreamReader(volumes)
            members = []
            try:
                rev = ZipReverseExtractor()
                eocd_pos, eocd_tuple = rev._find_eocd(reader, reader.total_size)
                _, disk_num, cd_disk_num, _, _, cd_size, cd_offset, _ = eocd_tuple
                is_z64, z64_tuple = rev._check_zip64(reader, eocd_pos)
                if is_z64 and z64_tuple is not None:
                    disk_num = z64_tuple[4]
                    cd_disk_num = z64_tuple[5]
                    cd_size = z64_tuple[8]
                    cd_offset = z64_tuple[9]
                if disk_num != 0 or cd_disk_num != 0:
                    safe_reclamation = False
                    unsafe_reasons.append("multi-disk ZIP disk numbers are non-zero")

                with zipfile.ZipFile(reader, "r") as zf:
                    infolist = zf.infolist()
                    infolist.sort(key=lambda info: info.header_offset)

                    seen = {collision_key(Path(v.path)) for v in volumes} | {collision_key(journal_p)}
                    file_dests: set[Path] = set()
                    for info in infolist:
                        dest = _sanitize_path(info.filename, out_path)
                        dkey = collision_key(dest)
                        if dkey in seen or (check_output_collisions and dest.exists() and not (info.is_dir() and dest.is_dir())):
                            raise FileExistsError(dest)
                        seen.add(dkey)
                        if not info.is_dir():
                            file_dests.add(dest)
                            stage = dest.with_name(dest.name + ".unpack_part")
                            skey = collision_key(stage)
                            if skey in seen or (check_output_collisions and stage.exists()):
                                raise FileExistsError(stage)
                            seen.add(skey)
                    for info in infolist:
                        dest = _sanitize_path(info.filename, out_path)
                        if any(parent in file_dests for parent in dest.parents):
                            raise CorruptionError(f"Member path collides with parent file: {info.filename}")

                    prev_end = 0
                    cd_boundary = min(cd_offset, eocd_pos, reader.total_size)

                    for info in infolist:
                        m_safe = True
                        if info.flag_bits & 0x01:
                            m_safe = False
                            unsafe_reasons.append(f"encrypted entry '{info.filename}'")
                        if info.flag_bits & 0x08:
                            m_safe = False
                            unsafe_reasons.append(f"data descriptor flag (bit 3) on '{info.filename}'")
                        if info.compress_type not in (0, 8):
                            m_safe = False
                            unsafe_reasons.append(f"compression method {info.compress_type} on '{info.filename}'")

                        data_offset = info.header_offset
                        end_offset = info.header_offset
                        reader.seek(info.header_offset)
                        lfh_buf = reader.read(30)
                        if len(lfh_buf) != 30 or not lfh_buf.startswith(SIG_LFH):
                            m_safe = False
                            unsafe_reasons.append(f"invalid LFH at {info.header_offset} for '{info.filename}'")
                        else:
                            (
                                _,
                                _,
                                lfh_flags,
                                lfh_method,
                                _,
                                _,
                                lfh_crc,
                                lfh_comp,
                                lfh_uncomp,
                                fn_len,
                                extra_len,
                            ) = struct.unpack(STRUCT_LFH, lfh_buf)
                            if lfh_comp == 0xFFFFFFFF or lfh_uncomp == 0xFFFFFFFF:
                                reader.seek(info.header_offset + 30 + fn_len)
                                extra_bytes = reader.read(extra_len)
                                lfh_uncomp, lfh_comp = _parse_zip64_lfh_sizes(extra_bytes, lfh_uncomp, lfh_comp)
                            data_offset = info.header_offset + 30 + fn_len + extra_len
                            end_offset = data_offset + info.compress_size
                            if (
                                lfh_flags != info.flag_bits
                                or lfh_method != info.compress_type
                                or lfh_comp != info.compress_size
                                or lfh_uncomp != info.file_size
                                or lfh_crc != info.CRC
                            ):
                                m_safe = False
                                unsafe_reasons.append(f"LFH/CD metadata mismatch for '{info.filename}'")
                            if info.header_offset < prev_end or end_offset > cd_boundary or end_offset > reader.total_size:
                                m_safe = False
                                unsafe_reasons.append(f"overlapping or out-of-bounds extent for '{info.filename}'")

                        if not m_safe:
                            safe_reclamation = False

                        if end_offset > info.header_offset:
                            first_v = max(0, min(len(volumes) - 1, bisect.bisect_right(reader._offsets, info.header_offset) - 1))
                            last_v = max(first_v, min(len(volumes) - 1, bisect.bisect_right(reader._offsets, end_offset - 1) - 1))
                            prev_end = max(prev_end, end_offset)
                        else:
                            first_v = last_v = 0

                        if verify_streams and not info.is_dir():
                            running_crc = 0
                            actual_len = 0
                            with zf.open(info) as src:
                                while blk := src.read(1024 * 1024):
                                    running_crc = zlib.crc32(blk, running_crc)
                                    actual_len += len(blk)
                            if actual_len != info.file_size:
                                raise CorruptArchiveError(
                                    f"Size mismatch in '{info.filename}': expected {info.file_size}, got {actual_len}"
                                )
                            if (running_crc & 0xFFFFFFFF) != info.CRC:
                                raise ZipChecksumError(
                                    f"CRC32 mismatch in '{info.filename}': expected {info.CRC:08x}, got {running_crc & 0xFFFFFFFF:08x}"
                                )

                        members.append({
                            "filename": info.filename,
                            "is_dir": info.is_dir(),
                            "compress_type": info.compress_type,
                            "flag_bits": info.flag_bits,
                            "compressed_size": info.compress_size,
                            "uncompressed_size": info.file_size,
                            "crc32": info.CRC,
                            "header_offset": info.header_offset,
                            "data_offset": data_offset,
                            "first_vol": first_v,
                            "last_vol": last_v,
                        })
            finally:
                reader.close()

            state = {
                "version": 1,
                "format": "multipart_zip",
                "root": str(out_path),
                "volumes": [
                    [Path(v.path).name, rar_store.identity(Path(v.path)), v.start_offset, v.size]
                    for v in volumes
                ],
                "members": members,
                "completed_members": [],
                "unlink_intent": [],
            }
            completed_set = set()
            verified_items = [
                "ZIP EOCD & Central Directory",
                "Local File Header offsets & dependency map",
            ]
            if verify_streams:
                verified_items.append("full member stream decompression & CRC32 checks")
            else:
                verified_items.append("member stream decompression skipped (--no-verify)")
            if keep_archive:
                safe_reclamation = False
                unsafe_reasons = []
                verified_items.append("keep all source volumes")
            elif safe_reclamation:
                verified_items.append("member-level volume reclamation safety & persistence")
            else:
                verified_items.append("full volume retention fallback (layout/dependencies unsafe for progressive unlink)")

        budget = self._compute_zip_budget(
            state=state,
            volumes=volumes,
            out_path=out_path,
            journal_p=journal_p,
            cushion=cushion,
            safe_reclamation=safe_reclamation,
            resume=resume,
            extra_completed={reconciled_publishing} if reconciled_publishing else None,
        )

        return {
            "resume": resume,
            "state": state,
            "volumes": volumes,
            "out_path": out_path,
            "journal_path": journal_p,
            "safe_reclamation": safe_reclamation,
            "unsafe_reasons": unsafe_reasons,
            "verified_items": verified_items,
            "reconciled_publishing": reconciled_publishing,
            "budget": budget,
        }

    def _validate_zip_root(self, out_path: Path, volumes: list[VolumeInfo], journal_p: Path) -> None:
        if out_path.exists():
            if out_path.is_symlink():
                raise CorruptionError(f"Output destination cannot be a symlink: {out_path}")
            if not out_path.is_dir():
                raise FileExistsError(f"Output destination is not a directory: {out_path}")
        protected = {collision_key(Path(v.path)) for v in volumes} | {collision_key(journal_p)}
        if collision_key(out_path) in protected:
            raise FileExistsError(f"Output destination aliases protected archive/journal path: {out_path}")

    def _compute_zip_budget(
        self,
        *,
        state: dict[str, Any],
        volumes: list[VolumeInfo],
        out_path: Path,
        journal_p: Path,
        cushion: int,
        safe_reclamation: bool,
        resume: bool,
        extra_completed: set[str] | None = None,
    ) -> Any:
        from zeroextract.formats import rar_store

        existing_dest = rar_store._existing_ancestor(out_path)
        dest_dev = existing_dest.stat().st_dev
        dest_label = rar_store._filesystem_label(existing_dest)

        j_existing = rar_store._existing_ancestor(journal_p.parent)
        journal_dev = j_existing.stat().st_dev
        journal_label = rar_store._filesystem_label(j_existing)

        monitor = HeadroomMonitor()
        dev_labels: dict[int, str] = {dest_dev: dest_label, journal_dev: journal_label}
        dev_avail: dict[int, int] = {
            dest_dev: monitor.get_free_space(existing_dest),
            journal_dev: monitor.get_free_space(j_existing),
        }

        vol_devs: list[int | None] = []
        for v in volumes:
            vp = Path(v.path)
            if vp.exists():
                vc = rar_store.inspect_fs_capabilities(vp)
                vdev = vc["st_dev"]
                vol_devs.append(vdev)
                dev_labels.setdefault(vdev, vc["filesystem"])
                if vdev not in dev_avail:
                    dev_avail[vdev] = monitor.get_free_space(vp.parent)
            else:
                vol_devs.append(None)

        allocated_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        peak_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        reclaimed_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        first_over_budget: dict[str, Any] | None = None

        manifest_bytes = len(json.dumps(state, separators=(",", ":")).encode("utf-8")) if safe_reclamation else 0
        manifest_overhead = manifest_bytes * 2 + (4096 if safe_reclamation else 0)
        if safe_reclamation:
            if not resume:
                allocated_by_dev[journal_dev] += manifest_overhead
                peak_by_dev[journal_dev] = max(peak_by_dev[journal_dev], allocated_by_dev[journal_dev])
            else:
                peak_by_dev[journal_dev] = max(peak_by_dev[journal_dev], manifest_bytes + 4096)

            j_cushion = cushion if journal_dev == dest_dev else 0
            if peak_by_dev[journal_dev] + j_cushion > dev_avail[journal_dev]:
                req_j = peak_by_dev[journal_dev] + j_cushion
                first_over_budget = {
                    "step_index": 0,
                    "member_name": "<manifest>",
                    "volume_name": Path(volumes[0].path).name if volumes else None,
                    "filesystem": dev_labels[journal_dev],
                    "required_bytes": req_j,
                    "available_bytes": dev_avail[journal_dev],
                    "shortage_bytes": req_j - dev_avail[journal_dev],
                    "reason": "Restart journal metadata exceeds available space",
                }

        completed_set = set(state.get("completed_members", [])) | (extra_completed or set())
        members = state["members"]
        pending_per_vol: dict[int, set[str]] = {i: set() for i in range(len(volumes))}
        for m in members:
            if m["filename"] in completed_set:
                continue
            for v_i in range(max(0, m["first_vol"]), min(len(volumes), m["last_vol"] + 1)):
                pending_per_vol[v_i].add(m["filename"])

        released_vols: set[int] = set()
        if safe_reclamation:
            for v_i in range(len(volumes) - 1):
                vp = Path(volumes[v_i].path)
                if not vp.exists():
                    released_vols.add(v_i)
                elif len(pending_per_vol[v_i]) == 0 and v_i in set(state.get("unlink_intent", [])):
                    vdev = vol_devs[v_i]
                    if vdev is not None:
                        allocated_by_dev[vdev] -= volumes[v_i].size
                        reclaimed_by_dev[vdev] += volumes[v_i].size
                    released_vols.add(v_i)

        member_slack = 0
        step = 0
        for m in members:
            if m["filename"] in completed_set:
                continue
            step += 1
            if not m["is_dir"]:
                member_slack += 4096
                allocated_by_dev[dest_dev] += m["uncompressed_size"]
                if allocated_by_dev[dest_dev] > peak_by_dev[dest_dev]:
                    peak_by_dev[dest_dev] = allocated_by_dev[dest_dev]

                needed_now = allocated_by_dev[dest_dev] + member_slack + cushion
                if needed_now > dev_avail[dest_dev] and first_over_budget is None:
                    vname = Path(volumes[m["first_vol"]].path).name if volumes and m["first_vol"] < len(volumes) else None
                    first_over_budget = {
                        "step_index": step,
                        "member_name": m["filename"],
                        "volume_name": vname,
                        "filesystem": dev_labels[dest_dev],
                        "required_bytes": needed_now,
                        "available_bytes": dev_avail[dest_dev],
                        "shortage_bytes": needed_now - dev_avail[dest_dev],
                        "reason": (
                            "Largest outstanding allocation before next safe release exceeds available space"
                            if safe_reclamation
                            else "Full-retention output allocation exceeds available space"
                        ),
                    }

            if safe_reclamation:
                for v_i in range(max(0, m["first_vol"]), min(len(volumes), m["last_vol"] + 1)):
                    pending_per_vol[v_i].discard(m["filename"])
                for v_i in range(len(volumes) - 1):
                    if v_i not in released_vols and len(pending_per_vol[v_i]) == 0:
                        vdev = vol_devs[v_i]
                        if vdev is not None:
                            allocated_by_dev[vdev] -= volumes[v_i].size
                            reclaimed_by_dev[vdev] += volumes[v_i].size
                        released_vols.add(v_i)

        # Final volumes released only at completion (still track reclaimed stats)
        for v_i in range(len(volumes)):
            if v_i not in released_vols:
                vdev = vol_devs[v_i]
                if vdev is not None:
                    reclaimed_by_dev[vdev] += volumes[v_i].size
                released_vols.add(v_i)

        peak_dest = max(0, peak_by_dev[dest_dev])
        required_dest = peak_dest + member_slack + cushion
        if required_dest > dev_avail[dest_dev] and first_over_budget is None:
            first_over_budget = {
                "step_index": max(1, step),
                "member_name": members[-1]["filename"] if members else "<root>",
                "volume_name": Path(volumes[-1].path).name if volumes else None,
                "filesystem": dev_labels[dest_dev],
                "required_bytes": required_dest,
                "available_bytes": dev_avail[dest_dev],
                "shortage_bytes": required_dest - dev_avail[dest_dev],
                "reason": "Peak allocation plus safety cushion and cluster slack exceeds available space",
            }

        req_by_fs: dict[str, int] = {}
        avail_by_fs: dict[str, int] = {}
        peak_by_fs: dict[str, int] = {}
        recl_by_fs: dict[str, int] = {}
        fs_budgets: list[dict[str, Any]] = []
        for dev, label in dev_labels.items():
            if dev == dest_dev:
                req = required_dest
                pk = peak_dest
            elif dev == journal_dev:
                req = max(0, peak_by_dev[journal_dev])
                pk = max(0, peak_by_dev[journal_dev])
            else:
                req = 0
                pk = max(0, peak_by_dev.get(dev, 0))
            req_by_fs[label] = req_by_fs.get(label, 0) + req
            avail_by_fs[label] = dev_avail[dev]
            peak_by_fs[label] = peak_by_fs.get(label, 0) + pk
            recl_by_fs[label] = recl_by_fs.get(label, 0) + reclaimed_by_dev.get(dev, 0)
            fs_budgets.append({
                "filesystem": label,
                "st_dev": dev,
                "available_bytes": dev_avail[dev],
                "required_bytes": req,
                "peak_allocation_bytes": pk,
                "reclaimed_bytes": reclaimed_by_dev.get(dev, 0),
            })

        return rar_store.HeadroomEstimate(
            required_dest,
            peak_allocation=peak_dest,
            required_by_filesystem=req_by_fs,
            available_by_filesystem=avail_by_fs,
            peak_by_filesystem=peak_by_fs,
            reclaimed_by_filesystem=recl_by_fs,
            first_over_budget=first_over_budget,
            can_punch_by_volume=[],
            sparse_supported=False,
            persistence_supported=True,
            filesystem_budgets=fs_budgets,
        )

    def extract_and_clean(
        self,
        output_dir: str | os.PathLike,
        on_volume_done: Optional[Callable[[str, int], None]] = None,
        *,
        cushion: int = 0,
        verify_streams: bool = True,
        cancel_event: Optional[threading.Event] = None,
        journal_path: str | os.PathLike | None = None,
        keep_archive: bool = False,
    ) -> list[str]:
        """Streams through volumes, extracts members, and unlinks each volume safely when no longer needed."""
        from zeroextract.formats import rar_store

        out_path = Path(output_dir).resolve()
        plan_info = self.inspect_zip_plan(
            out_path,
            cushion=cushion,
            verify_streams=verify_streams,
            check_output_collisions=True,
            journal_path=journal_path,
            keep_archive=keep_archive,
        )
        budget = plan_info["budget"]
        dest_label = rar_store._filesystem_label(rar_store._existing_ancestor(out_path))
        avail_dest = budget.available_by_filesystem.get(dest_label, shutil.disk_usage(rar_store._existing_ancestor(out_path)).free)
        if budget.first_over_budget is not None or avail_dest < int(budget):
            fob = budget.first_over_budget
            if fob is not None:
                raise OSError(
                    errno.ENOSPC,
                    f"Multipart ZIP extraction needs {fob['required_bytes']} bytes on {fob['filesystem']} "
                    f"at {fob['member_name']}; {fob['available_bytes']} available",
                )
            raise OSError(errno.ENOSPC, f"Multipart ZIP extraction needs {int(budget)} output bytes")

        state = plan_info["state"]
        volumes: list[VolumeInfo] = plan_info["volumes"]
        journal_p: Path = plan_info["journal_path"]
        safe_reclamation: bool = plan_info["safe_reclamation"]
        resume: bool = plan_info["resume"]
        members: list[dict[str, Any]] = state["members"]

        if safe_reclamation:
            rar_store.manifest_key()

        out_path.mkdir(parents=True, exist_ok=True)
        reader = MultiVolumeStreamReader(volumes)
        self._reader = reader
        extracted_files: list[str] = []
        unlinked_volumes: set[int] = set()

        for idx, v in enumerate(volumes):
            if not Path(v.path).exists():
                reader.close_volume(idx)
                unlinked_volumes.add(idx)

        try:
            if safe_reclamation:
                if not resume:
                    rar_store.stage_manifest(journal_p, state)

                completed_list: list[str] = state.setdefault("completed_members", [])
                completed_set = set(completed_list)
                reconciled_pub = plan_info.get("reconciled_publishing")
                if reconciled_pub and reconciled_pub not in completed_set:
                    completed_list.append(reconciled_pub)
                    completed_set.add(reconciled_pub)
                    state.pop("publishing", None)
                    rar_store.stage_manifest(journal_p, state)
                pending_per_vol: dict[int, set[str]] = {i: set() for i in range(len(volumes))}
                for m in members:
                    if m["filename"] not in completed_set:
                        for v_i in range(max(0, m["first_vol"]), min(len(volumes), m["last_vol"] + 1)):
                            pending_per_vol[v_i].add(m["filename"])

                def _release_consumed_volumes(*, include_last: bool = False) -> None:
                    limit = len(volumes) if include_last else max(0, len(volumes) - 1)
                    for v_i in range(limit):
                        if v_i in unlinked_volumes:
                            continue
                        if not include_last and len(pending_per_vol[v_i]) > 0:
                            continue
                        unlink_intent = state.setdefault("unlink_intent", [])
                        if v_i not in unlink_intent:
                            unlink_intent.append(v_i)
                            rar_store.stage_manifest(journal_p, state)
                        reader.close_volume(v_i)
                        vp = Path(volumes[v_i].path)
                        if vp.exists():
                            self.cleaner.unlink_volume(str(vp))
                            sync_parent(vp)
                            if on_volume_done is not None:
                                on_volume_done(str(vp), v_i)
                        else:
                            sync_parent(vp)
                        unlinked_volumes.add(v_i)

                # Reconcile any volume already queued in unlink_intent on resume
                _release_consumed_volumes(include_last=False)

                for m in members:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Extraction cancelled by user.")
                    target_file = _sanitize_path(m["filename"], out_path)
                    if m["filename"] in completed_set:
                        if not m["is_dir"]:
                            extracted_files.append(str(target_file))
                        continue

                    if m["is_dir"]:
                        target_file.mkdir(parents=True, exist_ok=True)
                        sync_parent(target_file)
                    else:
                        target_file.parent.mkdir(parents=True, exist_ok=True)
                        tmp_target = target_file.with_name(target_file.name + ".unpack_part")
                        if tmp_target.exists():
                            tmp_target.unlink()
                        try:
                            self._extract_member_from_reader(
                                reader,
                                m,
                                tmp_target,
                                cancel_event=cancel_event,
                            )
                            state["publishing"] = m["filename"]
                            rar_store.stage_manifest(journal_p, state)
                            durable_replace(tmp_target, target_file)
                        except BaseException:
                            if tmp_target.exists():
                                try:
                                    tmp_target.unlink()
                                except OSError:
                                    pass
                            raise
                        extracted_files.append(str(target_file))

                    completed_list.append(m["filename"])
                    completed_set.add(m["filename"])
                    state.pop("publishing", None)
                    rar_store.stage_manifest(journal_p, state)
                    for v_i in range(max(0, m["first_vol"]), min(len(volumes), m["last_vol"] + 1)):
                        pending_per_vol[v_i].discard(m["filename"])
                    _release_consumed_volumes(include_last=False)

                _release_consumed_volumes(include_last=True)
                if journal_p.exists():
                    journal_p.unlink()
                    sync_parent(journal_p)
            else:
                # Unsafe layout/dependencies fallback: retain ALL source volumes until every
                # member is extracted, fsynced, verified, and durably replaced.
                with zipfile.ZipFile(reader) as zf:
                    infolist = zf.infolist()
                    infolist.sort(key=lambda info: info.header_offset)
                    for info in infolist:
                        if cancel_event is not None and cancel_event.is_set():
                            raise InterruptedError("Extraction cancelled by user.")
                        target_file = _sanitize_path(info.filename, out_path)
                        if info.is_dir():
                            target_file.mkdir(parents=True, exist_ok=True)
                            sync_parent(target_file)
                        else:
                            target_file.parent.mkdir(parents=True, exist_ok=True)
                            if keep_archive:
                                from zeroextract.safety.publish import staged_new_file

                                with zf.open(info) as src, staged_new_file(target_file) as f_out:
                                    self._copy_verified_zip_member(src, f_out, info, cancel_event)
                                extracted_files.append(str(target_file))
                                continue
                            tmp_target = target_file.with_name(target_file.name + ".unpack_part")
                            if tmp_target.exists():
                                tmp_target.unlink()
                            try:
                                with zf.open(info) as src, tmp_target.open("xb") as f_out:
                                    self._copy_verified_zip_member(src, f_out, info, cancel_event)
                                    f_out.flush()
                                    sync_file(f_out.fileno())
                                durable_replace(tmp_target, target_file)
                            except BaseException:
                                if tmp_target.exists():
                                    try:
                                        tmp_target.unlink()
                                    except OSError:
                                        pass
                                raise
                            extracted_files.append(str(target_file))
        finally:
            reader.close()

        if not safe_reclamation and not keep_archive:
            for v_i in range(len(volumes)):
                if v_i not in unlinked_volumes:
                    vp = Path(volumes[v_i].path)
                    if vp.exists() and rar_store.inspect_fs_capabilities(vp)["persistence_supported"]:
                        self.cleaner.unlink_volume(str(vp))
                        sync_parent(vp)
                        unlinked_volumes.add(v_i)
                        if on_volume_done is not None:
                            on_volume_done(str(vp), v_i)

        return extracted_files

    @staticmethod
    def _copy_verified_zip_member(src, output, info: zipfile.ZipInfo, cancel_event) -> None:
        crc = 0
        while chunk := src.read(1024 * 1024):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Extraction cancelled by user.")
            if output.write(chunk) != len(chunk):
                raise OSError("Short output write")
            crc = zlib.crc32(chunk, crc)
        if output.tell() != info.file_size:
            raise CorruptArchiveError(f"Incorrect size for {info.filename}")
        if (crc & 0xFFFFFFFF) != info.CRC:
            raise ZipChecksumError(f"CRC32 mismatch for {info.filename}")

    def _extract_member_from_reader(
        self,
        reader: MultiVolumeStreamReader,
        member: dict[str, Any],
        tmp_target: Path,
        *,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        reader.seek(member["data_offset"])
        remaining = member["compressed_size"]
        method = member["compress_type"]
        if method == 0:
            decompressor = None
        elif method == 8:
            decompressor = zlib.decompressobj(-15)
        else:
            raise ValueError(f"Unsupported compression method {method} for '{member['filename']}'")

        running_crc = 0
        written = 0
        with tmp_target.open("xb") as f_out:
            while remaining > 0:
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Extraction cancelled by user.")
                chunk = reader.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise EOFError(f"Unexpected EOF reading '{member['filename']}'")
                remaining -= len(chunk)
                if decompressor is None:
                    out_chunk = chunk
                else:
                    try:
                        out_chunk = decompressor.decompress(chunk)
                    except zlib.error as exc:
                        raise CorruptArchiveError(
                            f"Corrupted DEFLATE stream for '{member['filename']}': {exc}"
                        ) from exc
                if out_chunk:
                    if f_out.write(out_chunk) != len(out_chunk):
                        raise OSError("Short output write")
                    running_crc = zlib.crc32(out_chunk, running_crc) & 0xFFFFFFFF
                    written += len(out_chunk)
            if decompressor is not None:
                try:
                    trailing = decompressor.flush()
                except zlib.error as exc:
                    raise CorruptArchiveError(
                        f"Corrupted DEFLATE stream for '{member['filename']}': {exc}"
                    ) from exc
                if trailing:
                    if f_out.write(trailing) != len(trailing):
                        raise OSError("Short output write")
                    running_crc = zlib.crc32(trailing, running_crc) & 0xFFFFFFFF
                    written += len(trailing)
            if written != member["uncompressed_size"]:
                raise CorruptArchiveError(
                    f"Incorrect size for {member['filename']}: expected {member['uncompressed_size']}, got {written}"
                )
            if running_crc != member["crc32"]:
                raise ZipChecksumError(
                    f"CRC32 mismatch for {member['filename']}: expected {member['crc32']:08x}, got {running_crc:08x}"
                )
            f_out.flush()
            sync_file(f_out.fileno())

    def extract(
        self,
        first_volume_path: str | os.PathLike | None = None,
        output_dir: str | os.PathLike | None = None,
        on_volume_done: Optional[Callable[[str, int], None]] = None,
        **kwargs: Any,
    ) -> list[str]:
        """Convenience method for extraction with optional volume path override."""
        if first_volume_path is not None:
            self.first_volume_path = os.fspath(first_volume_path)
        if output_dir is None:
            raise ValueError("output_dir must be specified")
        return self.extract_and_clean(output_dir, on_volume_done=on_volume_done, **kwargs)


def default_output_dir(archive_path: str | os.PathLike) -> Path:
    """Computes a clean default output directory for single or multi-volume archives.

    Strips multi-volume part suffixes (e.g. ``.part01.rar``, ``.7z.001``, ``.zip.001``)
    so ``game.part01.rar`` extracts into ``game/`` instead of ``game.part01/``.
    """
    p = Path(archive_path)
    tar_stem = re.sub(r"\.tar\.(gz|bz2|xz)$", "", p.name, flags=re.IGNORECASE)
    if tar_stem and tar_stem != p.name:
        return p.parent / tar_stem
    base, _ = MultiVolumeStreamer()._parse_part_index(p.name)
    folder_name = base if (base and base != p.name) else p.stem
    return p.parent / folder_name


def zip_journal_sidecar(archive_path: str | os.PathLike) -> Path:
    """Returns the persistent restart journal sidecar path for a multipart ZIP set."""
    base = default_output_dir(archive_path)
    return base.with_name("." + base.name + ZIP_JOURNAL_SUFFIX)


def _sidecar_candidates(path: Path) -> list[Path]:
    """Returns matching multi-volume restart journal sidecar paths for ``path``."""
    name = path.name
    if name.endswith(RAR_STORE_JOURNAL_SUFFIX) or name.endswith(ZIP_JOURNAL_SUFFIX):
        return [path]
    base = default_output_dir(path)
    rar_sc = base.with_name("." + base.name + RAR_STORE_JOURNAL_SUFFIX)
    zip_sc = base.with_name("." + base.name + ZIP_JOURNAL_SUFFIX)
    suffix = path.suffix.lower()
    if suffix == ".rar" or re.match(r"^\.r\d{2,}$", suffix):
        return [rar_sc]
    if suffix == ".zip" or re.match(r"^\.z\d{2,}$", suffix) or re.match(r"^.*\.zip\.\d+$", name, re.IGNORECASE):
        return [zip_sc]
    if re.match(r"^\.\d{3,}$", suffix):
        return [zip_sc, rar_sc]
    return []


def _pick_existing_resume_target(
    candidate: Path,
    sidecar: Path,
    all_paths: list[Path],
) -> str:
    """Chooses an existing volume (or sidecar) path representing a resumed multi-volume set."""
    if candidate.exists():
        return str(candidate.resolve())

    for other in all_paths:
        if other.exists() and sidecar in _sidecar_candidates(other):
            return str(other.resolve())

    try:
        record = json.loads(sidecar.read_text(encoding="utf-8"))
        state = record.get("state", {})
        for vol_entry in state.get("volumes", []):
            vol_name = vol_entry[0]
            vp = sidecar.parent / vol_name
            if vp.exists():
                return str(vp.resolve())
    except Exception:
        pass

    return str(sidecar.resolve())


def deduplicate_archive_inputs(paths: list[str]) -> list[str]:
    """Collapses multiple parts of the same split archive into one extraction/resume target.

    Handles both intact multi-volume sequences (collapsing to the first volume) and
    resumed sequences where earlier volumes were already unlinked alongside an existing
    ``.rar-store-journal.json`` or ``.zip-multi-journal.json`` sidecar.
    Preserves input order and leaves standalone single-volume or non-existent paths intact.
    """
    streamer = MultiVolumeStreamer()
    parsed_paths = [Path(raw) for raw in paths]
    seen_sets: set[str] = set()
    result: list[str] = []

    for raw, p in zip(paths, parsed_paths):
        # 1. Check existing resume sidecars first (even if part01 was deleted)
        existing_sc = next((sc for sc in _sidecar_candidates(p) if sc.exists()), None)
        if existing_sc is not None:
            sc_key = f"sidecar:{collision_key(existing_sc)}"
            if sc_key not in seen_sets:
                seen_sets.add(sc_key)
                result.append(_pick_existing_resume_target(p, existing_sc, parsed_paths))
            continue

        if not p.exists():
            result.append(raw)
            continue

        try:
            volumes = streamer.discover_volumes(str(p))
        except Exception:
            volumes = []

        if len(volumes) > 1:
            first_vol = str(Path(volumes[0]).resolve())
            vol_key = f"vol:{collision_key(Path(first_vol))}"
            if vol_key not in seen_sets:
                seen_sets.add(vol_key)
                result.append(first_vol)
        else:
            resolved_key = f"single:{collision_key(p)}"
            if resolved_key not in seen_sets:
                seen_sets.add(resolved_key)
                result.append(raw)

    return result
