"""Verified payload maps and resumable extraction for multipart RAR4 Store."""

from __future__ import annotations

import ctypes
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path, PureWindowsPath
import secrets
import shutil
import struct
import sys
import tempfile
from typing import Any
import zlib

from zeroextract.formats.multi_volume import MultiVolumeStreamer, default_output_dir
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.fs.sparse import SparseError, SparsePuncher, get_volume_root
from zeroextract.fs.volume_cleaner import VolumeCleaner
from zeroextract.safety.exceptions import CorruptionError
from zeroextract.safety.journal import durable_replace, sync_parent

SIGNATURE = b"Rar!\x1a\x07\x00"
BATCH = 16 * 1024 * 1024
ALIGN = 65536
SUFFIX = ".rar-store-journal.json"

_FILE_ATTRIBUTE_READONLY = 0x00000001
_INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
_FILE_SUPPORTS_SPARSE_FILES = 0x00000040
_FILE_READ_ONLY_VOLUME = 0x00080000


class ExternalDecoderRequired(Exception):
    """This RAR feature requires a full-space decoder."""


class HeadroomEstimate(int):
    """Integer byte requirement carrying per-filesystem peak and budget breakdown."""

    def __new__(
        cls,
        value: int,
        *,
        peak_allocation: int = 0,
        required_by_filesystem: dict[str, int] | None = None,
        available_by_filesystem: dict[str, int] | None = None,
        peak_by_filesystem: dict[str, int] | None = None,
        reclaimed_by_filesystem: dict[str, int] | None = None,
        first_over_budget: dict[str, Any] | None = None,
        can_punch_by_volume: list[bool] | None = None,
        sparse_supported: bool = False,
        persistence_supported: bool = True,
        filesystem_budgets: list[dict[str, Any]] | None = None,
    ) -> "HeadroomEstimate":
        obj = super().__new__(cls, int(value))
        obj.peak_allocation = int(peak_allocation)
        obj.required_by_filesystem = dict(required_by_filesystem or {})
        obj.available_by_filesystem = dict(available_by_filesystem or {})
        obj.peak_by_filesystem = dict(peak_by_filesystem or {})
        obj.reclaimed_by_filesystem = dict(reclaimed_by_filesystem or {})
        obj.first_over_budget = first_over_budget
        obj.can_punch_by_volume = list(can_punch_by_volume or [])
        obj.sparse_supported = bool(sparse_supported)
        obj.persistence_supported = bool(persistence_supported)
        obj.filesystem_budgets = list(filesystem_budgets or [])
        return obj


def _norm_path_key(path: Path) -> str:
    resolved = path.resolve() if path.exists() else path.absolute()
    text = str(resolved)
    return os.path.normcase(text) if os.name == "nt" else text


def _existing_ancestor(path: Path) -> Path:
    for candidate in (path, *path.parents):
        if candidate.exists():
            return candidate
    return Path(os.path.abspath(os.sep))


def _filesystem_label(existing_path: Path) -> str:
    """Returns the mount root / volume root label for an existing path."""
    resolved = existing_path.resolve()
    if sys.platform == "win32":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_vol_path = getattr(kernel32, "GetVolumePathNameW", None)
        if get_vol_path is not None:
            get_vol_path.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
            get_vol_path.restype = wintypes.BOOL
            buf = ctypes.create_unicode_buffer(1024)
            if get_vol_path(str(resolved), buf, len(buf)) and buf.value:
                return buf.value
        return get_volume_root(resolved)

    try:
        target_dev = resolved.stat().st_dev
    except OSError:
        return str(resolved)
    cur = resolved if resolved.is_dir() else resolved.parent
    while cur.parent != cur:
        try:
            if cur.parent.stat().st_dev != target_dev:
                break
        except OSError:
            break
        cur = cur.parent
    return str(cur)


def inspect_fs_capabilities(
    path: Path,
    puncher: SparsePuncher | None = None,
) -> dict[str, Any]:
    """Validates sparse and persistence capabilities on the filesystem hosting ``path``."""
    puncher = puncher or SparsePuncher()
    existing = _existing_ancestor(path)
    st = existing.stat()
    st_dev = st.st_dev
    fs_label = _filesystem_label(existing)

    read_only = False
    win_sparse_flag = True
    fs_name = "posix" if os.name != "nt" else "unknown"

    if sys.platform == "win32":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetVolumeInformationW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPWSTR,
            wintypes.DWORD,
        ]
        kernel32.GetVolumeInformationW.restype = wintypes.BOOL
        kernel32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetFileAttributesW.restype = wintypes.DWORD

        vol_root = get_volume_root(existing)
        vol_name = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        serial = wintypes.DWORD()
        max_len = wintypes.DWORD()
        flags = wintypes.DWORD()
        ok = kernel32.GetVolumeInformationW(
            vol_root,
            vol_name,
            260,
            ctypes.byref(serial),
            ctypes.byref(max_len),
            ctypes.byref(flags),
            fs_buf,
            260,
        )
        if not ok:
            err = getattr(ctypes, "get_last_error", lambda: 0)()
            return {
                "st_dev": st_dev,
                "filesystem": fs_label,
                "fs_name": fs_name,
                "read_only": False,
                "sparse_supported": False,
                "persistence_supported": False,
                "reason": f"GetVolumeInformationW failed for '{vol_root}' (error {err})",
            }
        fs_name = fs_buf.value or "unknown"
        read_only = bool(flags.value & _FILE_READ_ONLY_VOLUME)
        win_sparse_flag = bool(flags.value & _FILE_SUPPORTS_SPARSE_FILES)

        if path.exists() and path.is_file():
            attrs = kernel32.GetFileAttributesW(str(path))
            if attrs != _INVALID_FILE_ATTRIBUTES and (attrs & _FILE_ATTRIBUTE_READONLY):
                read_only = True
    elif hasattr(os, "statvfs"):
        try:
            stv = os.statvfs(existing)
            st_rdonly = getattr(os, "ST_RDONLY", 1)
            read_only = bool(stv.f_flag & st_rdonly)
        except OSError as exc:
            return {
                "st_dev": st_dev,
                "filesystem": fs_label,
                "fs_name": fs_name,
                "read_only": False,
                "sparse_supported": False,
                "persistence_supported": False,
                "reason": f"statvfs failed for '{existing}': {exc}",
            }
        if path.exists() and path.is_file() and not os.access(path, os.W_OK):
            read_only = True

    try:
        puncher_sparse = bool(puncher.is_sparse_supported(existing))
    except (SparseError, OSError):
        puncher_sparse = False

    if path.exists() and path.is_symlink():
        return {
            "st_dev": st_dev,
            "filesystem": fs_label,
            "fs_name": fs_name,
            "read_only": read_only,
            "sparse_supported": False,
            "persistence_supported": False,
            "reason": f"Symbolic link not permitted for durable operation: {path}",
        }

    writable_dir = os.access(existing if existing.is_dir() else existing.parent, os.W_OK)
    persistence_supported = (not read_only) and writable_dir
    sparse_supported = (not read_only) and win_sparse_flag and puncher_sparse
    reason = None
    if read_only:
        reason = f"Filesystem '{fs_label}' or target is read-only"
    elif not writable_dir:
        reason = f"Directory '{existing}' is not writable"
    elif not sparse_supported:
        reason = f"Filesystem '{fs_label}' ({fs_name}) does not support sparse hole punching"

    return {
        "st_dev": st_dev,
        "filesystem": fs_label,
        "fs_name": fs_name,
        "read_only": read_only,
        "sparse_supported": sparse_supported,
        "persistence_supported": persistence_supported,
        "reason": reason,
    }


def _state_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "").strip()
        if not base:
            base = os.environ.get("APPDATA", "").strip()
        if base:
            return Path(base) / "ZeroExtract"
        try:
            return Path.home() / "AppData" / "Local" / "ZeroExtract"
        except RuntimeError:
            return Path(tempfile.gettempdir()) / "ZeroExtract"

    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    if xdg:
        return Path(xdg) / "ZeroExtract"
    try:
        return Path.home() / ".local" / "state" / "ZeroExtract"
    except RuntimeError:
        return Path(tempfile.gettempdir()) / "ZeroExtract"


def sidecar(path):
    base = default_output_dir(path)
    return base.with_name("." + base.name + SUFFIX)


def identity(path):
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_size]


_WIN_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    "CONIN$", "CONOUT$",
    *(f"COM{i}" for i in range(1, 10)),
    "COM\u00b9", "COM\u00b2", "COM\u00b3",
    *(f"LPT{i}" for i in range(1, 10)),
    "LPT\u00b9", "LPT\u00b2", "LPT\u00b3",
})


def _is_windows_reserved_name(component: str) -> bool:
    """Version-portable Windows reserved device-name check without deprecation warnings."""
    stem = component.partition(".")[0].partition(":")[0].rstrip(" ").upper()
    return stem in _WIN_RESERVED_NAMES


def target_for(root, name):
    p = PureWindowsPath(name)
    parts = name.replace("\\", "/").split("/")
    if (p.anchor or any(part in ("", ".", "..") or part.endswith((" ", "."))
                        or _is_windows_reserved_name(part)
                        or any(c in '<>:"|?*' or ord(c) < 32 for c in part)
                        for part in parts)):
        raise CorruptionError(f"Unsafe member path: {name!r}")
    dest = root.joinpath(*parts)
    if dest.resolve() != dest or not dest.is_relative_to(root):
        raise CorruptionError(f"Redirected output path: {dest}")
    return dest


def blocks(path, last):
    """Accept only the RAR4 structures whose metadata and extent we understand."""
    size = path.stat().st_size
    with path.open("rb") as src:
        if src.read(7) != SIGNATURE:
            raise ExternalDecoderRequired()
        main_seen = False
        files = 0
        while src.tell() < size:
            base = src.read(7)
            if len(base) != 7:
                raise CorruptionError(f"Short header in {path.name}")
            check, kind, flags, length = struct.unpack("<HBHH", base)
            if length < 7:
                raise CorruptionError(f"Invalid header length in {path.name}")
            header = base + src.read(length - 7)
            if len(header) != length or zlib.crc32(header[2:]) & 0xffff != check:
                raise CorruptionError(f"Header checksum failed in {path.name}")
            if not main_seen:
                if kind != 0x73 or length < 13 or not flags & 1:
                    raise CorruptionError(f"Invalid volume header in {path.name}")
                if flags & (0x80 | 0x08):
                    raise ExternalDecoderRequired()
                main_seen = True
            elif kind == 0x7b:
                if bool(flags & 1) == last or src.tell() != size or not files:
                    raise CorruptionError(f"Incomplete or unexpected end of {path.name}")
                return
            elif kind == 0x74 and length >= 32:
                if header[25] != 0x30 or flags & (0x04 | 0x10 | 0x200 | 0x400):
                    raise ExternalDecoderRequired()
                packed, unpacked, host, crc = struct.unpack_from("<IIBI", header, 7)
                name_len, attrs = struct.unpack_from("<HI", header, 26)
                if host == 3 and ((attrs >> 12) & 15) not in (0, 4, 8):
                    raise ExternalDecoderRequired()
                offset = 32
                if flags & 0x100:
                    if length < 40:
                        raise CorruptionError("Short large-file header")
                    hi_pack, hi_unpack = struct.unpack_from("<II", header, 32)
                    packed += hi_pack << 32
                    unpacked += hi_unpack << 32
                    offset += 8
                if offset + name_len > length or src.tell() + packed > size:
                    raise CorruptionError(f"Invalid file extent in {path.name}")
                raw = header[offset:offset + name_len]
                if not raw.isascii():
                    raise ExternalDecoderRequired()
                files += 1
                yield raw.decode("ascii"), flags, src.tell(), packed, unpacked, crc
                src.seek(packed, 1)
            else:
                raise ExternalDecoderRequired()
    raise CorruptionError(f"Missing end marker in {path.name}")


def _validate_root_and_protected(volumes: list[Path], root: Path, journal: Path) -> None:
    if root.exists():
        if root.is_symlink():
            raise CorruptionError(f"Output destination cannot be a symlink: {root}")
        if not root.is_dir():
            raise FileExistsError(f"Output destination is not a directory: {root}")
    if journal.is_symlink() or cursor_path(journal).is_symlink():
        raise CorruptionError("Recovery metadata path cannot be a symlink")
    protected_keys = {_norm_path_key(p) for p in [*volumes, journal, cursor_path(journal)]}
    if _norm_path_key(root) in protected_keys:
        raise FileExistsError(f"Output destination aliases protected archive/journal path: {root}")
    for p in volumes:
        if p.exists() and not p.is_file():
            raise CorruptionError(f"Volume path is not a regular file: {p}")


def plan(volumes, root, journal, *, batch_size: int | None = None):
    if not volumes:
        raise CorruptionError("No RAR4 volumes supplied")
    root = root.resolve()
    journal = journal.parent.resolve() / journal.name
    volumes = [v.parent.resolve() / v.name for v in volumes]
    _validate_root_and_protected(volumes, root, journal)

    cleaner = VolumeCleaner()
    if len(volumes) > 1 and all(cleaner.is_split_volume(v) for v in volumes):
        try:
            MultiVolumeStreamer().validate_volume_sequence([str(v) for v in volumes])
        except ValueError as exc:
            raise CorruptionError(str(exc)) from exc

    effective_batch = BATCH if batch_size is None else max(1, int(batch_size))
    members = []
    seen = {_norm_path_key(path) for path in [*volumes, journal, cursor_path(journal)]}
    active = None
    running = 0
    for index, volume in enumerate(volumes):
        if not volume.exists():
            raise FileNotFoundError(f"Missing volume: {volume}")
        if volume.is_symlink():
            raise CorruptionError(f"Volume cannot be a symlink: {volume}")
        if volume.stat().st_nlink != 1:
            raise CorruptionError(f"Volume has multiple hard links: {volume}")
        with volume.open("rb") as src:
            for name, flags, offset, size, expected, crc in blocks(volume, index == len(volumes) - 1):
                dest = target_for(root, name)
                if bool(flags & 1) != bool(active) or (active and active["name"] != name):
                    raise CorruptionError(f"Broken split chain at {name}")
                if active is None:
                    stage = staging(dest)
                    for path in (dest, stage):
                        key = _norm_path_key(path)
                        if key in seen or path.exists() and not (
                            path == dest and flags & 0xe0 == 0xe0 and dest.is_dir()
                        ):
                            raise FileExistsError(f"Output collision: {path}")
                        seen.add(key)
                    active = {"name": name, "dir": flags & 0xe0 == 0xe0, "chunks": [], "size": 0}
                    members.append(active)
                    running = 0
                if active["dir"] and (size or flags & 3):
                    raise CorruptionError("Unexpected data in a directory record")
                src.seek(offset)
                remaining = size
                while remaining:
                    start = src.tell()
                    step = effective_batch - (start % ALIGN)
                    if step <= 0:
                        step = effective_batch
                    count = min(remaining, step)
                    data = src.read(count)
                    if len(data) != count:
                        raise CorruptionError(f"Short read in {volume.name}")
                    running = zlib.crc32(data, running)
                    active["chunks"].append([index, start, count, active["size"],
                                             hashlib.sha256(data).hexdigest(), running])
                    active["size"] += count
                    remaining -= count
                if not flags & 2:
                    if active["size"] != expected or running != crc:
                        raise CorruptionError(f"Stored size or CRC mismatch: {name}")
                    active["crc"] = crc
                    active = None
    if active or not members:
        raise CorruptionError("Incomplete RAR member set")
    outputs = {target_for(root, m["name"]) for m in members if not m["dir"]}
    for m in members:
        if any(parent in outputs for parent in target_for(root, m["name"]).parents):
            raise CorruptionError("Member path collides with a parent file")
    return {
        "version": 1,
        "root": str(root),
        "volumes": [[p.name, identity(p)] for p in volumes],
        "members": members,
        "unlink_intent": [],
        "batch_size": effective_batch,
    }


def staging(dest):
    return dest.with_name(dest.name + ".unpack_part")


def cursor_path(journal):
    return journal.with_suffix(".cursor")


# Two preallocated slots. A torn slot loses to the last valid generation.
# A slot records the number of consecutive batches verified and fsynced.
def save_cursor(file, count):
    raw = struct.pack("<Q", count)
    file.seek((count % 2) * 40)
    file.write(raw + hashlib.sha256(raw).digest())
    file.flush()
    os.fsync(file.fileno())


def read_cursor(file):
    file.seek(0)
    counts = []
    for _ in range(2):
        slot = file.read(40)
        if len(slot) == 40 and hashlib.sha256(slot[:8]).digest() == slot[8:]:
            counts.append(struct.unpack("<Q", slot[:8])[0])
    if not counts:
        raise CorruptionError("No valid durable checkpoint")
    return max(counts)


def manifest_key():
    folder = _state_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "recovery.key"
    if not path.exists():
        fd, tmp = tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(secrets.token_bytes(32))
                f.flush()
                os.fsync(f.fileno())
            try:
                os.link(tmp, path)
                sync_parent(path)
            except FileExistsError:
                pass
            except OSError:
                if not path.exists():
                    durable_replace(Path(tmp), path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except FileNotFoundError:
                    pass
    key = path.read_bytes()
    if len(key) != 32:
        raise CorruptionError("Invalid recovery authentication key")
    return key


def signature(journal, state):
    payload = json.dumps([str(journal.resolve()), state], separators=(",", ":")).encode()
    return hmac.new(manifest_key(), payload, hashlib.sha256).hexdigest()


def load_manifest(journal):
    record = json.loads(journal.read_text(encoding="utf-8"))
    state = record["state"]
    if not hmac.compare_digest(record["mac"], signature(journal, state)):
        raise CorruptionError("Recovery manifest authentication failed")
    return state


def stage_manifest(journal, state):
    fd, name = tempfile.mkstemp(dir=journal.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"state": state, "mac": signature(journal, state)}, fh, separators=(",", ":"))
            fh.flush()
            os.fsync(fh.fileno())
        durable_replace(temp, journal)
    except Exception:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass
        raise


def _compute_volume_release_schedule(state: dict[str, Any], num_volumes: int) -> tuple[list[int], list[int], list[bool]]:
    """Computes for each volume i the last chunk ordinal, last member index, and whether member ends there."""
    vol_last_chunk = [0] * num_volumes
    vol_last_member = [-1] * num_volumes
    vol_finishes_member = [False] * num_volumes

    ordinal = 0
    for m_idx, member in enumerate(state["members"]):
        chunks = member["chunks"]
        num_chunks = len(chunks)
        for c_idx, chunk in enumerate(chunks):
            ordinal += 1
            v_idx = chunk[0]
            if 0 <= v_idx < num_volumes:
                vol_last_chunk[v_idx] = ordinal
                vol_last_member[v_idx] = m_idx
                vol_finishes_member[v_idx] = (c_idx == num_chunks - 1)

    # Monotonic cumulative boundary: volume i cannot be released until volumes <= i are done.
    for i in range(1, num_volumes):
        if vol_last_chunk[i] < vol_last_chunk[i - 1]:
            vol_last_chunk[i] = vol_last_chunk[i - 1]
            vol_last_member[i] = vol_last_member[i - 1]
            vol_finishes_member[i] = vol_finishes_member[i - 1]

    return vol_last_chunk, vol_last_member, vol_finishes_member


def _consume_range(ranges: list[list[int]], low: int, high: int) -> int:
    """Subtracts [low, high) from a mutable list of [offset, length] extents, returning bytes freed."""
    if high <= low or not ranges:
        return 0
    freed = 0
    updated: list[list[int]] = []
    for start, length in ranges:
        end = start + length
        ov_start = max(start, low)
        ov_end = min(end, high)
        if ov_end <= ov_start:
            updated.append([start, length])
            continue
        freed += ov_end - ov_start
        if ov_start > start:
            updated.append([start, ov_start - start])
        if ov_end < end:
            updated.append([ov_end, end - ov_end])
    ranges[:] = updated
    return freed


def _consume_all(ranges: list[list[int]]) -> int:
    freed = sum(length for _, length in ranges)
    ranges.clear()
    return freed


def headroom(
    state: dict[str, Any],
    volumes: list[Path],
    root: Path,
    cushion: int,
    *,
    journal_path: Path | None = None,
    committed: int = 0,
    available_by_dev: dict[int, int] | None = None,
    puncher: SparsePuncher | None = None,
) -> HeadroomEstimate:
    """Simulates RAR4 Store allocation and reclamation per st_dev filesystem.

    Credits sparse punching and progressive volume unlinking ONLY when the
    volume resides on the same st_dev filesystem as the destination root.
    Reports peak allocation and the first step exceeding available budget.
    """
    existing = _existing_ancestor(root)
    dest_dev = existing.stat().st_dev
    dest_label = _filesystem_label(existing)

    if journal_path is not None:
        j_existing = _existing_ancestor(journal_path.parent)
    elif volumes:
        j_existing = _existing_ancestor(volumes[0].parent)
    else:
        j_existing = existing
    journal_dev = j_existing.stat().st_dev
    journal_label = _filesystem_label(j_existing)

    puncher = puncher or SparsePuncher()
    monitor = HeadroomMonitor()

    dev_labels: dict[int, str] = {dest_dev: dest_label, journal_dev: journal_label}
    dev_avail: dict[int, int] = {}
    if available_by_dev:
        dev_avail.update(available_by_dev)

    if dest_dev not in dev_avail:
        dev_avail[dest_dev] = monitor.get_free_space(existing)
    if journal_dev not in dev_avail:
        dev_avail[journal_dev] = monitor.get_free_space(j_existing)

    dest_caps = inspect_fs_capabilities(root, puncher)
    journal_caps = inspect_fs_capabilities(j_existing, puncher)

    vol_devs: list[int | None] = []
    can_punch: list[bool] = []
    vol_ranges: list[list[list[int]]] = []
    vol_persistence_ok = True

    for vol in volumes:
        if not vol.exists():
            vol_devs.append(None)
            can_punch.append(False)
            vol_ranges.append([])
            continue
        vcaps = inspect_fs_capabilities(vol, puncher)
        vdev = vcaps["st_dev"]
        vol_devs.append(vdev)
        dev_labels.setdefault(vdev, vcaps["filesystem"])
        if vdev not in dev_avail:
            dev_avail[vdev] = monitor.get_free_space(vol.parent)
        if not vcaps["persistence_supported"]:
            vol_persistence_ok = False
        sparse_ok = bool(vcaps["sparse_supported"])
        can_punch.append(sparse_ok)
        if sparse_ok:
            try:
                extents = puncher.get_allocated_ranges(vol, 0, None)
                vol_ranges.append([[a, b] for a, b in extents if b > 0])
            except (SparseError, OSError):
                can_punch[-1] = False
                vol_ranges.append([[0, vol.stat().st_size]])
        else:
            vol_ranges.append([[0, vol.stat().st_size]])

    num_vols = len(volumes)
    vol_last_chunk, _, _ = _compute_volume_release_schedule(state, num_vols)
    unlink_intent = set(state.get("unlink_intent", []))

    allocated_by_dev: dict[int, int] = {dev: 0 for dev in dev_labels}
    peak_by_dev: dict[int, int] = {dev: 0 for dev in dev_labels}
    reclaimed_by_dev: dict[int, int] = {dev: 0 for dev in dev_labels}
    first_over_budget: dict[str, Any] | None = None

    manifest_bytes = len(json.dumps(state, separators=(",", ":")).encode("utf-8"))
    manifest_overhead = manifest_bytes * 2 + 4096
    is_resume = bool(committed > 0 or (journal_path is not None and journal_path.exists()))
    if not is_resume:
        allocated_by_dev[journal_dev] += manifest_overhead
        peak_by_dev[journal_dev] = max(peak_by_dev[journal_dev], allocated_by_dev[journal_dev])
    else:
        # Staging manifest replacement transiently writes a second copy.
        transient_j = manifest_bytes + 4096
        peak_by_dev[journal_dev] = max(peak_by_dev[journal_dev], transient_j)

    # Check journal metadata headroom first
    j_cushion = cushion if journal_dev == dest_dev else 0
    if peak_by_dev[journal_dev] + j_cushion > dev_avail[journal_dev]:
        req_j = peak_by_dev[journal_dev] + j_cushion
        first_over_budget = {
            "step_index": 0,
            "member_name": "<manifest>",
            "volume_name": volumes[0].name if volumes else None,
            "filesystem": dev_labels[journal_dev],
            "required_bytes": req_j,
            "available_bytes": dev_avail[journal_dev],
            "shortage_bytes": req_j - dev_avail[journal_dev],
            "reason": "Manifest and checkpoint metadata exceed available space",
        }

    # If resuming with volumes already queued in unlink_intent whose chunks are committed,
    # their verification-before-unlink releases them prior to new writes.
    released_vols: set[int] = set()
    for v_idx in range(num_vols):
        if not volumes[v_idx].exists():
            released_vols.add(v_idx)
        elif v_idx in unlink_intent and committed >= vol_last_chunk[v_idx] and vol_last_chunk[v_idx] > 0:
            freed = _consume_all(vol_ranges[v_idx])
            vdev = vol_devs[v_idx]
            if vdev is not None:
                allocated_by_dev[vdev] -= freed
                reclaimed_by_dev[vdev] += freed
            released_vols.add(v_idx)

    ordinal = 0
    member_slack = ALIGN  # Active staging slack
    for member in state["members"]:
        member_started = False
        if not member["chunks"] and not member["dir"]:
            member_slack += 4096
        for i, start, count, _, _, _ in member["chunks"]:
            ordinal += 1
            if ordinal <= committed:
                continue
            if not member_started:
                member_slack += 4096
                member_started = True

            allocated_by_dev[dest_dev] += count
            if allocated_by_dev[dest_dev] > peak_by_dev[dest_dev]:
                peak_by_dev[dest_dev] = allocated_by_dev[dest_dev]

            needed_now = allocated_by_dev[dest_dev] + member_slack + cushion
            if needed_now > dev_avail[dest_dev] and first_over_budget is None:
                first_over_budget = {
                    "step_index": ordinal,
                    "member_name": member["name"],
                    "volume_name": volumes[i].name if i < len(volumes) else None,
                    "filesystem": dev_labels[dest_dev],
                    "required_bytes": needed_now,
                    "available_bytes": dev_avail[dest_dev],
                    "shortage_bytes": needed_now - dev_avail[dest_dev],
                    "reason": "Uncommitted output batch exceeds available space before next safe reclamation",
                }

            vdev = vol_devs[i] if i < len(vol_devs) else None
            if i < len(can_punch) and can_punch[i] and vdev is not None:
                low = max(ALIGN, (start + ALIGN - 1) // ALIGN * ALIGN)
                high = (start + count) // ALIGN * ALIGN
                if high > low:
                    punched = _consume_range(vol_ranges[i], low, high)
                    if punched > 0:
                        allocated_by_dev[vdev] -= punched
                        reclaimed_by_dev[vdev] += punched

            for rel_idx in range(num_vols):
                if rel_idx in released_vols:
                    continue
                if vol_last_chunk[rel_idx] > 0 and ordinal >= vol_last_chunk[rel_idx]:
                    freed = _consume_all(vol_ranges[rel_idx])
                    rdev = vol_devs[rel_idx]
                    if rdev is not None and freed > 0:
                        allocated_by_dev[rdev] -= freed
                        reclaimed_by_dev[rdev] += freed
                    released_vols.add(rel_idx)

    # Final cleanup of any zero-chunk trailing volumes
    for rel_idx in range(num_vols):
        if rel_idx not in released_vols:
            freed = _consume_all(vol_ranges[rel_idx])
            rdev = vol_devs[rel_idx]
            if rdev is not None and freed > 0:
                allocated_by_dev[rdev] -= freed
                reclaimed_by_dev[rdev] += freed
            released_vols.add(rel_idx)

    peak_dest = max(0, peak_by_dev[dest_dev])
    required_dest = peak_dest + member_slack + cushion
    if required_dest > dev_avail[dest_dev] and first_over_budget is None:
        first_over_budget = {
            "step_index": max(1, ordinal),
            "member_name": state["members"][-1]["name"] if state["members"] else "<root>",
            "volume_name": volumes[-1].name if volumes else None,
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

    return HeadroomEstimate(
        required_dest,
        peak_allocation=peak_dest,
        required_by_filesystem=req_by_fs,
        available_by_filesystem=avail_by_fs,
        peak_by_filesystem=peak_by_fs,
        reclaimed_by_filesystem=recl_by_fs,
        first_over_budget=first_over_budget,
        can_punch_by_volume=can_punch,
        sparse_supported=any(can_punch),
        persistence_supported=bool(
            dest_caps["persistence_supported"]
            and journal_caps["persistence_supported"]
            and vol_persistence_ok
        ),
        filesystem_budgets=fs_budgets,
    )


def _validate_resume_state(
    journal: Path,
    root: Path,
    *,
    verify_committed_outputs: bool = True,
) -> tuple[dict[str, Any], list[Path], int]:
    """Loads and validates an existing RAR4 Store journal, cursor, volumes, and partial outputs."""
    state = load_manifest(journal)
    if state.get("version") != 1 or Path(state["root"]) != root:
        raise CorruptionError(f"Use the original destination {state.get('root')}")

    cursor = cursor_path(journal)
    if cursor.is_symlink() or not cursor.exists() or cursor.resolve() != cursor or cursor.stat().st_nlink != 1:
        raise CorruptionError("Recovery cursor missing, replaced, or linked")
    if identity(cursor) != state["cursor_id"]:
        raise CorruptionError("Recovery cursor replaced or resized")
    with cursor.open("rb") as checkpoint:
        committed = read_cursor(checkpoint)

    volumes: list[Path] = []
    unlink_intent = set(state.get("unlink_intent", []))
    raw_volumes = state["volumes"]
    vol_last_chunk, _, _ = _compute_volume_release_schedule(state, len(raw_volumes))
    total_ordinals = sum(len(m["chunks"]) for m in state["members"])
    if committed > total_ordinals:
        raise CorruptionError("Checkpoint exceeds the manifest")

    for idx, (name, expected_id) in enumerate(raw_volumes):
        path = journal.parent / name
        if (path.parent != journal.parent or Path(name).name != name
                or sidecar(path) != journal or path.is_symlink() or path.resolve() != path):
            raise CorruptionError("Invalid volume in journal")
        if path.exists():
            if path.stat().st_nlink != 1 or identity(path) != expected_id:
                raise CorruptionError(f"Volume replaced or resized: {name}")
        else:
            if idx not in unlink_intent or committed < vol_last_chunk[idx]:
                raise FileNotFoundError(f"Missing volume before durable completion: {name}")
        volumes.append(path)

    _validate_root_and_protected(volumes, root, journal)

    if verify_committed_outputs:
        ordinal = 0
        for member in state["members"]:
            dest = target_for(root, member["name"])
            if member["dir"]:
                continue
            temp = staging(dest)
            published = dest.exists()
            chunk_count = len(member["chunks"])
            if published and (temp.exists() or ordinal + chunk_count > committed):
                raise FileExistsError(dest)
            if published or temp.exists():
                check_path = dest if published else temp
                if check_path.is_symlink() or check_path.stat().st_nlink != 1:
                    raise CorruptionError(f"Unexpected output link: {check_path}")
                with check_path.open("rb") as out:
                    for _, _, count, output_offset, digest, _ in member["chunks"]:
                        ordinal += 1
                        if ordinal <= committed:
                            out.seek(output_offset)
                            if hashlib.sha256(out.read(count)).hexdigest() != digest:
                                raise CorruptionError(f"Output differs from checkpoint: {check_path} at {output_offset}")
                    if published:
                        out.seek(0)
                        crc = 0
                        while blk := out.read(1024 * 1024):
                            crc = zlib.crc32(blk, crc)
                        if out.tell() != member["size"] or crc != member["crc"]:
                            raise CorruptionError(f"Final size or checksum failed for {check_path}")
            else:
                # No file exists yet; any committed chunk for this member means output was lost/deleted.
                if committed > ordinal and chunk_count > 0:
                    raise CorruptionError(f"Committed output missing on resume: {dest}")
                ordinal += chunk_count

    return state, volumes, committed


def preflight_store(
    volumes: list[Path],
    root: Path,
    journal: Path,
    *,
    cushion: int = 0,
    batch_size: int | None = None,
    verify_committed_outputs: bool = True,
    puncher: SparsePuncher | None = None,
) -> dict[str, Any]:
    """Non-mutating preflight validation and budget simulation for RAR4 Store."""
    root = root.resolve()
    journal = journal.parent.resolve() / journal.name
    volumes = [v.parent.resolve() / v.name for v in volumes]
    puncher = puncher or SparsePuncher()
    resume = journal.exists()

    if resume:
        state, volumes, committed = _validate_resume_state(
            journal,
            root,
            verify_committed_outputs=verify_committed_outputs,
        )
        verified_items = [
            "HMAC recovery manifest",
            "dual-slot checkpoint cursor",
            "remaining volume identities & unlink intent",
        ]
        if verify_committed_outputs:
            verified_items.append("committed output SHA-256 & CRC32 integrity")
    else:
        state = plan(volumes, root, journal, batch_size=batch_size)
        committed = 0
        verified_items = [
            "RAR4 headers & header CRCs",
            "split chain continuity",
            "member sizes, CRC32s & chunk SHA-256s",
            "destination paths & source/journal collision safety",
        ]

    dest_caps = inspect_fs_capabilities(root, puncher)
    journal_caps = inspect_fs_capabilities(journal.parent, puncher)
    if not dest_caps["persistence_supported"]:
        raise PermissionError(dest_caps["reason"] or f"Destination '{root}' does not support durable persistence")
    if not journal_caps["persistence_supported"]:
        raise PermissionError(journal_caps["reason"] or f"Journal path '{journal}' does not support durable persistence")

    for vol in volumes:
        if vol.exists():
            vcaps = inspect_fs_capabilities(vol, puncher)
            if not vcaps["persistence_supported"]:
                raise ExternalDecoderRequired(vcaps["reason"] or f"Source volume '{vol}' is read-only")

    budget = headroom(
        state,
        volumes,
        root,
        cushion,
        journal_path=journal,
        committed=committed,
        puncher=puncher,
    )
    if budget.sparse_supported:
        verified_items.append("filesystem persistence & sparse hole-punch support")
    else:
        verified_items.append("filesystem persistence (sparse punching unavailable; volume-unlink only)")

    return {
        "resume": resume,
        "state": state,
        "volumes": volumes,
        "committed": committed,
        "budget": budget,
        "verified_items": verified_items,
        "reclamation_mode": "sparse+volume_unlink" if budget.sparse_supported else "volume_unlink",
    }


def run_store(
    volumes,
    root,
    journal,
    *,
    cushion=0,
    progress=None,
    cancel=None,
    saved=None,
    volume_done=None,
    dry=False,
    batch_size: int | None = None,
):
    root = root.resolve()
    journal = journal.parent.resolve() / journal.name
    volumes = [v.parent.resolve() / v.name for v in volumes]
    puncher = SparsePuncher()
    info = preflight_store(
        volumes,
        root,
        journal,
        cushion=cushion,
        batch_size=batch_size,
        verify_committed_outputs=True,
        puncher=puncher,
    )
    resume = info["resume"]
    state = info["state"]
    volumes = info["volumes"]
    committed = info["committed"]
    budget: HeadroomEstimate = info["budget"]
    can_punch = budget.can_punch_by_volume

    total = sum(m["size"] for m in state["members"])
    existing = _existing_ancestor(root)
    dest_label = _filesystem_label(existing)
    free = budget.available_by_filesystem.get(dest_label, shutil.disk_usage(existing).free)
    if budget.first_over_budget is not None or free < int(budget):
        fob = budget.first_over_budget
        if fob is not None:
            raise OSError(
                errno.ENOSPC,
                f"Store extraction requires {fob['required_bytes']} free bytes on {fob['filesystem']} "
                f"at {fob['member_name']} ({fob['volume_name']}); {fob['available_bytes']} available",
            )
        raise OSError(errno.ENOSPC, f"Store extraction requires {int(budget)} free bytes; {free} available")

    if dry:
        return (
            f"RAR4 Store: {len(state['members'])} entries, {total} bytes; "
            f"required {int(budget)}, available {free}, peak {budget.peak_allocation}"
        )

    # Validate recovery HMAC key persistence before creating destination or metadata files.
    manifest_key()

    root.mkdir(parents=True, exist_ok=True)
    cursor = cursor_path(journal)
    if not resume:
        # A prior crash before manifest publication cannot have authorized a punch.
        # Replace only an exclusively created temporary cursor; never truncate a link.
        fd, name = tempfile.mkstemp(dir=journal.parent)
        temp_cursor = Path(name)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(bytes(80))
                save_cursor(f, 0)
            durable_replace(temp_cursor, cursor)
        except Exception:
            if temp_cursor.exists():
                try:
                    temp_cursor.unlink()
                except OSError:
                    pass
            raise
        try:
            state["cursor_id"] = identity(cursor)
            state["unlink_intent"] = []
            stage_manifest(journal, state)
        except Exception:
            if not journal.exists() and cursor.exists():
                try:
                    cursor.unlink()
                except OSError:
                    pass
            raise

    if cursor.resolve() != cursor or cursor.stat().st_nlink != 1 or identity(cursor) != state["cursor_id"]:
        raise CorruptionError("Recovery cursor replaced or resized")

    num_vols = len(volumes)
    vol_last_chunk, vol_last_member, vol_finishes_member = _compute_volume_release_schedule(state, num_vols)
    released_in_run: set[int] = set()

    def _release_ready_volumes(upto_ordinal: int, completed_member_idx: int, *, include_last: bool = False) -> None:
        limit = num_vols if include_last else max(0, num_vols - 1)
        for v_idx in range(limit):
            if v_idx in released_in_run:
                continue
            last_c = vol_last_chunk[v_idx]
            if not include_last:
                if last_c == 0 or upto_ordinal < last_c:
                    continue
                if vol_finishes_member[v_idx] and completed_member_idx < vol_last_member[v_idx]:
                    continue
            vol = volumes[v_idx]
            unlink_intent = state.setdefault("unlink_intent", [])
            if v_idx not in unlink_intent:
                unlink_intent.append(v_idx)
                stage_manifest(journal, state)
            if vol.exists():
                if identity(vol) != state["volumes"][v_idx][1]:
                    raise CorruptionError(f"Volume changed before reclamation: {vol}")
                vol.unlink()
                sync_parent(vol)
                if volume_done:
                    volume_done(str(vol), v_idx)
            elif resume:
                sync_parent(vol)
            released_in_run.add(v_idx)

    ordinal = done = files = 0
    with cursor.open("r+b") as checkpoint:
        committed = read_cursor(checkpoint)
        for member_idx, member in enumerate(state["members"]):
            dest = target_for(root, member["name"])
            if member["dir"]:
                dest.mkdir(parents=True, exist_ok=True)
                sync_parent(dest)
                _release_ready_volumes(ordinal, member_idx)
                continue
            files += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = staging(dest)
            published = dest.exists()
            if published and (temp.exists() or not resume or ordinal + len(member["chunks"]) > committed):
                raise FileExistsError(dest)
            path = dest if published else temp
            if path.is_symlink() or path.exists() and path.stat().st_nlink != 1:
                raise CorruptionError(f"Unexpected output link: {path}")
            if not published and not temp.exists():
                fd, new_name = tempfile.mkstemp(dir=temp.parent)
                new_path = Path(new_name)
                try:
                    with os.fdopen(fd, "wb") as new_file:
                        os.fsync(new_file.fileno())
                    durable_replace(new_path, temp)
                except Exception:
                    if new_path.exists():
                        try:
                            new_path.unlink()
                        except OSError:
                            pass
                    raise
            mode = "rb" if published else ("r+b" if temp.exists() else "x+b")
            with path.open(mode) as out:
                sync_parent(path)
                for index, start, count, output_offset, digest, _ in member["chunks"]:
                    if cancel and cancel.is_set():
                        raise InterruptedError("Extraction paused")
                    ordinal += 1
                    vol = volumes[index]
                    if ordinal > committed:
                        if shutil.disk_usage(root).free < count + cushion:
                            raise OSError(errno.ENOSPC, "Insufficient space for the next batch")
                        with vol.open("rb") as src:
                            src.seek(start)
                            data = src.read(count)
                        if hashlib.sha256(data).hexdigest() != digest:
                            raise CorruptionError(f"Source changed: {vol.name} at {start}")
                        out.seek(output_offset)
                        if out.write(data) != count:
                            raise OSError("Short output write")
                        out.flush()
                        os.fsync(out.fileno())
                    out.seek(output_offset)
                    if hashlib.sha256(out.read(count)).hexdigest() != digest:
                        raise CorruptionError(f"Output differs from checkpoint: {path} at {output_offset}")
                    if ordinal > committed:
                        save_cursor(checkpoint, ordinal)
                    low = max(ALIGN, (start + ALIGN - 1) // ALIGN * ALIGN)
                    high = (start + count) // ALIGN * ALIGN
                    if index < len(can_punch) and can_punch[index] and vol.exists() and high > low:
                        if identity(vol) != state["volumes"][index][1]:
                            raise CorruptionError(f"Volume changed before reclamation: {vol}")
                        ranges = puncher.get_allocated_ranges(vol, low, high - low)
                        if ranges:
                            puncher.mark_as_sparse(vol)
                            puncher.punch_hole(vol, low, high - low)
                            if puncher.get_allocated_ranges(vol, low, high - low):
                                raise OSError(f"Filesystem retained the punched range in {vol.name}")
                            if saved:
                                saved(sum(max(0, min(high, a + b) - max(low, a)) for a, b in ranges))
                    done += count
                    if progress:
                        progress(member["name"], done, total, total)
                    _release_ready_volumes(ordinal, member_idx - 1)
                if not published:
                    out.truncate(member["size"])
                    out.flush()
                    os.fsync(out.fileno())
                out.seek(0)
                crc = 0
                while data := out.read(1024 * 1024):
                    crc = zlib.crc32(data, crc)
                if out.tell() != member["size"] or crc != member["crc"]:
                    raise CorruptionError(f"Final size or checksum failed for {path}")
            if not published:
                durable_replace(temp, dest)
            _release_ready_volumes(ordinal, member_idx)
        if committed > ordinal:
            raise CorruptionError("Checkpoint exceeds the manifest")

    _release_ready_volumes(ordinal, len(state["members"]), include_last=True)
    journal.unlink()
    sync_parent(journal)
    cursor.unlink()
    return files
