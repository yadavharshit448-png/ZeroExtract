"""Modern PySide6 Desktop Graphical User Interface for ZeroExtract."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
from pathlib import Path
import queue
import re
import site
import subprocess
import sys
import threading
import time
from typing import Any, Callable
import zipfile

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Qt, QTimer, Signal
    from PySide6.QtGui import QAction, QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent, QIcon
    from PySide6.QtWidgets import (
        QApplication,
        QCheckBox,
        QDialog,
        QFileDialog,
        QFrame,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QPushButton,
        QSizePolicy,
        QStackedWidget,
        QTreeWidget,
        QTreeWidgetItem,
        QVBoxLayout,
        QWidget,
    )
    HAS_PYSIDE6 = True
except ImportError:  # pragma: no cover - exercised in CLI-only / headless CI
    HAS_PYSIDE6 = False

from zeroextract import __version__
from zeroextract.app.inspect import ArchiveEntry as _ArchiveItem, inspect_archive
from zeroextract.app.preflight import PreflightReport, run_preflight
from zeroextract.cli.ui import TerminalUI
from zeroextract.cli.windows_setup import normalize_windows_path
from zeroextract.formats import rar_store
from zeroextract.formats.multi_volume import (
    MultiVolumeStreamer,
    ZIP_JOURNAL_SUFFIX,
    deduplicate_archive_inputs,
    default_output_dir,
    zip_journal_sidecar,
)
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.safety.journal import TransactionJournal


def run_gui_preflight(
    archive_path: str,
    *,
    output_dir: str | None = None,
    extract_here: bool = False,
    password: str | None = None,
    no_verify: bool = False,
    recover: bool = False,
    check_output_collisions: bool = True,
    keep_archive: bool = False,
) -> PreflightReport:
    """Routes GUI inspection, testing, and dry-run through the shared preflight engine."""
    return run_preflight(
        archive_path,
        output_dir=output_dir,
        extract_here=extract_here,
        password=password,
        no_verify=no_verify,
        chunk_size=1048576,
        min_headroom=10 * 1024 * 1024,
        recover=recover,
        check_output_collisions=check_output_collisions,
        keep_archive=keep_archive,
    )


def _explorer_set_key(action: str, archive_path_str: str) -> tuple[str, str, str]:
    """Returns a stable deduplication key across multi-volume parts and resume journals."""
    p = Path(archive_path_str).resolve()
    name = p.name
    lower = name.lower()
    for suffix, family in ((rar_store.SUFFIX, "rar"), (ZIP_JOURNAL_SUFFIX, "zip")):
        if lower.endswith(suffix):
            stem = name[1:-len(suffix)] if name.startswith(".") else name[:-len(suffix)]
            return action, os.path.normcase(str(p.parent / stem)), family
    base, _ = MultiVolumeStreamer()._parse_part_index(name)
    out_key = os.path.normcase(str(p.parent / (base if (base and base != name) else p.stem)))
    if lower.endswith(".rar") or (".part" in lower and lower.endswith(".rar")) or lower.endswith((".r00", ".r01")) or (
        len(p.suffix) >= 3 and p.suffix.lower().startswith(".r") and p.suffix[2:].isdigit()
    ):
        family = "rar"
    elif lower.endswith(".zip") or lower.endswith(".zip64") or ".zip." in lower or (
        len(p.suffix) >= 3 and p.suffix.lower().startswith(".z") and p.suffix[2:].isdigit()
    ):
        family = "zip"
    elif lower.endswith(".7z") or ".7z." in lower:
        family = "7z"
    else:
        family = p.suffix.lower()
    return action, out_key, family


def _resolve_pause_journal_info(
    archive_path_str: str,
    output_dir_str: str | None = None,
) -> tuple[str | None, bool]:
    """Resolves (journal_filename, is_retained_source) for paused GUI status copy."""
    if not archive_path_str:
        return None, False
    try:
        from zeroextract.app.inspect import (
            matches_multipart_zip_sidecar_candidate,
            matches_rar_store_sidecar_candidate,
        )
        from zeroextract.formats.multi_volume import (
            MultiVolumeStreamer,
            ZIP_JOURNAL_SUFFIX,
            zip_journal_sidecar,
        )
        from zeroextract.formats.rar_sparse import is_rar_file
        from zeroextract.formats.sevenz_sparse import is_7z_file
        from zeroextract.formats import rar_store

        arch_p = Path(archive_path_str)
        parent_resolved = arch_p.parent.resolve() if arch_p.parent.exists() else arch_p.parent
        arch_norm = parent_resolved / arch_p.name
        out_p = Path(output_dir_str) if output_dir_str else arch_p.parent

        # 1. Existing multipart resume sidecars
        store_sc = (
            arch_norm if arch_norm.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(arch_norm)
        ).resolve()
        if store_sc.exists() and matches_rar_store_sidecar_candidate(arch_norm):
            return store_sc.name, False

        zip_sc = (
            arch_norm if arch_norm.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(arch_norm)
        ).resolve()
        if zip_sc.exists() and matches_multipart_zip_sidecar_candidate(arch_norm):
            return zip_sc.name, False

        # 2. Live archive format classification (must not require external unrar/7z binaries)
        volumes = MultiVolumeStreamer(first_volume_path=str(arch_p)).discover_volumes(str(arch_p))
        first_p = Path(volumes[0]) if len(volumes) > 1 else arch_p

        if is_rar_file(first_p):
            if len(volumes) > 1:
                try:
                    vols = [Path(v) for v in volumes]
                    for i, vp in enumerate(vols):
                        rar_store.blocks(vp, i == len(vols) - 1)
                    return rar_store.sidecar(vols[0]).name, False
                except Exception:
                    pass
            j_path, _ = TransactionJournal.resolve_journal_path(first_p, out_p)
            return j_path.name, True

        if is_7z_file(first_p):
            j_path, _ = TransactionJournal.resolve_journal_path(first_p, out_p)
            return j_path.name, True

        if len(volumes) > 1:
            return zip_journal_sidecar(first_p).name, False

        j_path, _ = TransactionJournal.resolve_journal_path(arch_p, out_p)
        return j_path.name, False
    except Exception:
        pass
    return None, False


def _build_pause_status_text(
    archive_path_str: str,
    output_dir_str: str | None = None,
    *,
    journal_path_str: str | None = None,
) -> str:
    """Builds the GUI status message shown when extraction is paused/cancelled."""
    if journal_path_str:
        sidecar_name = Path(journal_path_str).name
        _, retained_source = _resolve_pause_journal_info(archive_path_str, output_dir_str)
    else:
        sidecar_name, retained_source = _resolve_pause_journal_info(archive_path_str, output_dir_str)

    lead = (
        "Your source archive files were kept intact."
        if retained_source
        else "The archive may already have been modified in-place."
    )
    if sidecar_name:
        return (
            f"{lead} Keep the extracted files, the remaining archive parts, "
            f"and {sidecar_name} together to resume."
        )
    return (
        f"{lead} Keep the extracted folder, the archive parts, "
        "and any progress journal file beside them together to resume."
    )


_SPLIT_PART_NAMES = (
    re.compile(r"(?P<base>.+)\.part[0-9]+\.rar", re.IGNORECASE),
    re.compile(r"(?P<base>.+)\.rar|(?P<legacy>.+)\.r[0-9]{2,}", re.IGNORECASE),
    re.compile(r"(?P<base>.+)\.zip\.[0-9]+", re.IGNORECASE),
    re.compile(r"(?P<base>.+)\.zip|(?P<legacy>.+)\.z[0-9]{2,}", re.IGNORECASE),
    re.compile(r"(?P<base>.+)\.7z\.[0-9]+", re.IGNORECASE),
    re.compile(r"(?P<base>.+)\.[0-9]{3,}", re.IGNORECASE),
)


def _split_part_family(path: Path) -> tuple[int, str] | None:
    for family, pattern in enumerate(_SPLIT_PART_NAMES):
        match = pattern.fullmatch(path.name)
        if match:
            base = match.group("base") or match.group("legacy")
            return family, os.path.normcase(base)
    return None


def _plan_part_moves(archive: Path, selected: list[str]) -> list[tuple[Path, Path]]:
    """Plan same-drive moves without replacing or copying any archive parts."""
    archive = archive.resolve()
    family = _split_part_family(archive)
    target_drive = archive.parent.stat().st_dev
    moves = []
    destinations = set()
    for raw_path in selected:
        source = Path(raw_path)
        if source.is_symlink() or not source.is_file() or source.stat().st_nlink != 1:
            raise ValueError(f"Choose a regular archive part without links: {source.name}")
        source = source.resolve()
        if family is None or _split_part_family(source) != family:
            raise ValueError(f"{source.name} does not match the naming pattern of {archive.name}.")
        if source.parent == archive.parent:
            continue
        if source.stat().st_dev != target_drive:
            raise ValueError(f"{source.name} is on another drive. Select parts from the archive's drive.")
        destination = archive.parent / source.name
        dest_key = os.path.normcase(destination.name)
        if destination.exists() or destination.is_symlink() or dest_key in destinations:
            raise ValueError(f"A file named {source.name} already exists in the archive folder or selection.")
        moves.append((source, destination))
        destinations.add(dest_key)
    return moves


def _move_archive_part(source: Path, destination: Path) -> None:
    if sys.platform == "win32":
        source.rename(destination)  # Windows rename fails if the destination exists.
        return
    # POSIX rename can replace an existing file. Creating the destination link
    # first keeps the move on the same filesystem and refuses any collision.
    os.link(source, destination)
    try:
        source.unlink()
    except OSError:
        destination.unlink()
        raise


def _archive_output_dir(archive: str) -> Path:
    path = Path(archive)
    for sidecar, suffix in ((rar_store.sidecar, rar_store.SUFFIX), (zip_journal_sidecar, ZIP_JOURNAL_SUFFIX)):
        journal = path if path.name.endswith(suffix) else sidecar(path)
        if journal.is_file():
            try:
                return Path(rar_store.load_manifest(journal)["root"])
            except (KeyError, TypeError, ValueError, OSError):
                break
    return default_output_dir(path)


def _archive_disk_usage_reader(archive: str) -> Callable[[], int | None]:
    """Measure the same set of archive parts throughout an extraction."""
    path = Path(archive).resolve()
    try:
        manifest = next((
            candidate for candidate in (zip_journal_sidecar(path), rar_store.sidecar(path))
            if candidate.is_file()
        ), None)
        if path.name.endswith((ZIP_JOURNAL_SUFFIX, rar_store.SUFFIX)):
            manifest = path
        if manifest is not None:
            parts = [manifest.parent / entry[0] for entry in rar_store.load_manifest(manifest)["volumes"]]
        else:
            parts = [Path(part) for part in MultiVolumeStreamer().discover_volumes(path)]
    except (OSError, ValueError, KeyError, TypeError):
        return lambda: None

    if sys.platform == "win32":
        get_size = ctypes.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
        get_size.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD))
        get_size.restype = wintypes.DWORD

        def part_usage(part: Path) -> int:
            high = wintypes.DWORD()
            ctypes.set_last_error(0)
            low = get_size(str(part), ctypes.byref(high))
            if low == 0xFFFFFFFF:
                error = ctypes.get_last_error()
                if error in (2, 3):
                    return 0
                if error:
                    raise ctypes.WinError(error)
            return (high.value << 32) | low

    else:
        def part_usage(part: Path) -> int:
            try:
                info = part.stat()
            except FileNotFoundError:
                return 0
            return info.st_blocks * 512

    def read_usage() -> int | None:
        try:
            return sum(part_usage(part) for part in parts)
        except (OSError, AttributeError):
            return None

    return read_usage


def _format_bytes_human(num_bytes: int) -> str:
    """Formats a byte count into a human-readable string."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{int(num_bytes)} B"


def _parse_drop_paths(raw_data: str) -> list[str]:
    """Parses braced or space-separated drag-and-drop file path payloads."""
    paths: list[str] = []
    buf = ""
    in_braces = False
    for ch in raw_data:
        if ch == "{":
            in_braces = True
            buf = ""
        elif ch == "}":
            in_braces = False
            if buf:
                paths.append(buf)
                buf = ""
        elif ch == " " and not in_braces:
            if buf:
                paths.append(buf)
                buf = ""
        else:
            buf += ch
    if buf:
        paths.append(buf)
    return paths


def _friendly_error_message(raw_error: str) -> str:
    """Converts technical extraction errors into plain-English guidance."""
    lower = raw_error.lower()
    for missing, package, winget, brew, apt in (
        ("no rar extraction tool found", "UnRAR", "RARLab.WinRAR", None, "unrar"),
        ("no 7-zip extraction tool found", "7-Zip", "7zip.7zip", "sevenzip", "7zip"),
    ):
        if missing in lower:
            if sys.platform == "win32":
                command = f"winget install --exact --id {winget}"
            elif sys.platform == "darwin":
                command = (
                    f"brew install {brew}" if brew else
                    "Get the macOS download from https://www.rarlab.com/download.htm and put unrar in /usr/local/bin."
                )
            elif sys.platform.startswith("linux"):
                command = f"sudo apt install {apt} (Debian or Ubuntu)"
            else:
                return f"Install {package} for your operating system, then try again."
            return f"Install {package} to open this archive, then try again.\n\n{command}"
    if lower.startswith(("output already exists:", "output collision:")):
        path = raw_error.split(":", 1)[1].strip()
        return f"A destination file already exists. Choose a different output folder for this archive.\n\n{path}"
    if "cannot safely resume" in lower or "previously completed" in lower or "missing or modified" in lower:
        return (
            "Some already-extracted files are missing or changed and were already removed from the archive. "
            "Keep your archive, extracted folder, and progress file together, or restore the missing files from a backup before resuming."
        )
    if "journal" in lower or "schema version" in lower or "schema_version" in lower:
        return (
            "The resume progress file is damaged or incompatible. ZeroExtract left it untouched on disk — "
            "keep your archive, extracted folder, and progress file together, or remove/back up the broken "
            "progress file if you need a fresh start."
        )
    if "password" in lower or "encrypted" in lower:
        return "This archive is password-protected. Click 'Password' and enter the correct password, then try again."
    if "crc" in lower or "corrupt" in lower or "checksum" in lower:
        return "The archive appears damaged or incomplete. Try re-downloading the archive parts before extracting."
    if "headroom" in lower or "disk space" in lower or "no space" in lower or "budget" in lower:
        return "Not enough free disk space to safely finish extracting. Free up a little space or choose another drive."
    if "end of central directory" in lower or "eocd" in lower:
        return "This ZIP file's index is damaged. Open 'Advanced' and enable 'Fix damaged ZIP', then try again."
    if "not found" in lower or "no such file" in lower:
        return "One or more archive files could not be found. Make sure all parts are in the same folder."
    return raw_error.strip() or "Something went wrong during extraction. Open 'Details / Log' below for full details."


def _open_folder(folder_path: str) -> None:
    """Opens a folder in the OS file explorer."""
    target = str(Path(folder_path).resolve())
    if sys.platform == "win32":
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def _inspect_archive_entries(
    archive_path_str: str,
    password: str | None = None,
) -> tuple[list[_ArchiveItem], list[str]]:
    """Reads archive member listings via the shared application inspection layer.

    Returns:
        Tuple of (normalized entries, discovered volume paths).
    """
    inspection = inspect_archive(archive_path_str, password=password)
    return inspection.entries, inspection.volumes


def _build_folder_view(
    items: list[_ArchiveItem],
    current_prefix: str,
    filter_text: str = "",
) -> list[tuple[str, str, str, str, str, bool]]:
    """Computes rows for the current folder or search filter in the archive browser.

    Returns:
        List of (kind, display_name, size_str, packed_str, type_str, is_dir) tuples.
        `kind` is 'up', 'dir', or 'file'.
    """
    query = filter_text.strip().lower()
    rows: list[tuple[str, str, str, str, str, bool]] = []

    if query:
        for item in items:
            if item.is_dir:
                continue
            if query in item.name.lower():
                ext = Path(item.name).suffix.lstrip(".").upper() or "File"
                rows.append((
                    "file",
                    item.name,
                    _format_bytes_human(item.size),
                    _format_bytes_human(item.packed_size),
                    ext,
                    False,
                ))
        rows.sort(key=lambda r: r[1].lower())
        return rows

    prefix = current_prefix.strip("/")
    prefix_slash = f"{prefix}/" if prefix else ""

    if prefix:
        rows.append(("up", "..", "", "", "Parent Folder", True))

    dirs: dict[str, tuple[int, int]] = {}
    files: list[_ArchiveItem] = []

    for item in items:
        norm = item.name.strip("/")
        if not norm:
            continue
        if prefix_slash:
            if not norm.startswith(prefix_slash):
                continue
            rel = norm[len(prefix_slash):]
        else:
            rel = norm

        if not rel:
            continue

        if "/" in rel:
            top_dir = rel.split("/", 1)[0]
            prev_sz, prev_pk = dirs.get(top_dir, (0, 0))
            if not item.is_dir:
                dirs[top_dir] = (prev_sz + item.size, prev_pk + item.packed_size)
            elif top_dir not in dirs:
                dirs[top_dir] = (0, 0)
        elif item.is_dir:
            if rel not in dirs:
                dirs[rel] = (0, 0)
        else:
            files.append(item)

    for d_name in sorted(dirs.keys(), key=str.lower):
        sz, pk = dirs[d_name]
        rows.append((
            "dir",
            d_name,
            _format_bytes_human(sz) if sz > 0 else "",
            _format_bytes_human(pk) if pk > 0 else "",
            "File Folder",
            True,
        ))

    for f_item in sorted(files, key=lambda x: Path(x.name).name.lower()):
        leaf = f_item.name.rstrip("/").split("/")[-1]
        ext = Path(leaf).suffix.lstrip(".").upper() or "File"
        rows.append((
            "file",
            leaf,
            _format_bytes_human(f_item.size),
            _format_bytes_human(f_item.packed_size),
            ext,
            False,
        ))

    return rows


_DARK_THEME = {
    "bg": "#0b1120",
    "surface": "#121b2b",
    "card": "#151f31",
    "card_alt": "#182438",
    "border": "#2b3a50",
    "text": "#f1f5fc",
    "muted": "#a9b8cc",
    "accent": "#8cb8ff",
    "accent_hover": "#afceff",
    "accent_text": "#10254a",
    "warning_bg": "#2a1d06",
    "warning_border": "#92400e",
    "input_bg": "#0f172a",
    "hover": "#273549",
    "drop_bg": "#0f192d",
    "drop_active": "#13294b",
}

_LIGHT_THEME = {
    "bg": "#f1f5f9",
    "surface": "#ffffff",
    "card": "#ffffff",
    "card_alt": "#f8fafc",
    "border": "#cbd5e1",
    "text": "#0f172a",
    "muted": "#475569",
    "accent": "#255abe",
    "accent_hover": "#184aab",
    "accent_text": "#ffffff",
    "warning_bg": "#fef3c7",
    "warning_border": "#f59e0b",
    "input_bg": "#ffffff",
    "hover": "#e2e8f0",
    "drop_bg": "#f8fafc",
    "drop_active": "#e0f2fe",
}


def _build_stylesheet(dark: bool) -> str:
    """Generates a unified QSS stylesheet for dark or light mode."""
    t = _DARK_THEME if dark else _LIGHT_THEME
    font = "'Segoe UI', 'Inter', sans-serif" if sys.platform == "win32" else "'Inter', 'DejaVu Sans', sans-serif"
    return f"""
        QMainWindow, QDialog {{
            background-color: {t['bg']};
            color: {t['text']};
            font-family: {font};
            font-size: 13px;
        }}
        QWidget {{
            color: {t['text']};
            font-family: {font};
        }}
        QMenu, QToolTip {{
            background-color: {t['surface']};
            color: {t['text']};
            border: 1px solid {t['border']};
        }}
        QMenu::item {{
            padding: 7px 18px 7px 26px;
        }}
        QMenu::item:selected {{
            background-color: {t['drop_active']};
        }}
        QFrame#TopBar, QFrame#FooterBar {{
            background-color: {t['surface']};
            border-bottom: 1px solid {t['border']};
        }}
        QFrame#FooterBar {{
            border-bottom: none;
            border-top: 1px solid {t['border']};
        }}
        QFrame#Card, QFrame#OutcomeCard {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 12px;
        }}
        QFrame#MetricCard {{
            background-color: {t['card_alt']};
            border-radius: 8px;
        }}
        QFrame#DropZone {{
            background-color: {t['drop_bg']};
            border: 1px dashed {t['border']};
            border-radius: 12px;
        }}
        QFrame#DropZone[dragActive="true"] {{
            background-color: {t['drop_active']};
            border: 1px dashed {t['accent']};
        }}
        QFrame#WarningBanner {{
            background-color: {t['warning_bg']};
            border: 1px solid {t['warning_border']};
            border-radius: 10px;
        }}
        QLabel#AppTitle {{
            font-size: 16px;
            font-weight: 700;
            color: {t['text']};
        }}
        QLabel#HeroTitle {{
            font-size: 34px;
            font-weight: 700;
            color: {t['text']};
        }}
        QLabel#HeroSubtitle {{
            font-size: 13px;
            color: {t['muted']};
        }}
        QLabel#SectionTitle {{
            font-size: 18px;
            font-weight: 700;
        }}
        QLabel#MutedLabel {{
            color: {t['muted']};
            font-size: 12px;
        }}
        QLabel#MetricTitle {{
            color: {t['muted']};
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel#MetricValue {{
            color: {t['text']};
            font-size: 18px;
            font-weight: 700;
        }}
        QLabel#MetricValueAccent {{
            color: {t['accent']};
            font-size: 18px;
            font-weight: 700;
        }}
        QLabel#PillBadge {{
            background-color: {t['card_alt']};
            border: 1px solid {t['border']};
            border-radius: 10px;
            padding: 4px 10px;
            font-size: 12px;
            font-weight: 600;
            color: {t['muted']};
        }}
        QLabel#VolumeBadge {{
            background-color: {t['drop_active']};
            border: 1px solid {t['accent']};
            border-radius: 10px;
            padding: 4px 10px;
            font-size: 12px;
            font-weight: 600;
            color: {t['accent']};
        }}
        QPushButton {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 8px;
            padding: 8px 14px;
            font-weight: 600;
            color: {t['text']};
        }}
        QPushButton:hover {{
            background-color: {t['hover']};
        }}
        QPushButton:disabled {{
            color: {t['muted']};
        }}
        QPushButton#PrimaryBtn {{
            background-color: {t['accent']};
            border: 2px solid transparent;
            color: {t['accent_text']};
            padding: 10px 18px;
            font-size: 13px;
            font-weight: 700;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: {t['accent_hover']};
        }}
        QPushButton:focus, QPushButton#GhostBtn:focus, QTreeWidget:focus {{
            border-color: {t['accent']};
        }}
        QPushButton#PrimaryBtn:focus {{
            border-color: {t['text']};
        }}
        QPushButton#PrimaryBtn:disabled {{
            background-color: {t['card_alt']};
            color: {t['muted']};
        }}
        QPushButton#GhostBtn {{
            background-color: transparent;
            border: 1px solid {t['border']};
            padding: 6px 11px;
            font-size: 12px;
        }}
        QLineEdit {{
            background-color: {t['input_bg']};
            border: 1px solid {t['border']};
            border-radius: 8px;
            padding: 7px 10px;
            color: {t['text']};
        }}
        QLineEdit:focus {{
            border-color: {t['accent']};
        }}
        QTreeWidget {{
            background-color: {t['surface']};
            border: 1px solid {t['border']};
            border-radius: 10px;
            alternate-background-color: {t['card_alt']};
            outline: 0;
        }}
        QTreeWidget::item {{
            padding: 5px 6px;
        }}
        QTreeWidget::item:selected {{
            background-color: {t['drop_active']};
            color: {t['text']};
        }}
        QHeaderView::section {{
            background-color: {t['card']};
            color: {t['muted']};
            border: none;
            border-bottom: 1px solid {t['border']};
            padding: 6px 8px;
            font-weight: 600;
            font-size: 12px;
        }}
        QProgressBar {{
            background-color: {t['input_bg']};
            border: 1px solid {t['border']};
            border-radius: 8px;
            height: 16px;
            text-align: center;
            font-weight: 700;
            font-size: 11px;
        }}
        QProgressBar::chunk {{
            background-color: {t['accent']};
            border-radius: 7px;
        }}
        QPlainTextEdit {{
            background-color: {t['input_bg']};
            border: 1px solid {t['border']};
            border-radius: 8px;
            font-family: 'Consolas', 'Courier New', monospace;
            font-size: 11px;
            color: {t['muted']};
        }}
        QCheckBox {{
            spacing: 8px;
            font-size: 13px;
        }}
    """


def _resolve_icon_path() -> Path | None:
    meipass = getattr(sys, "_MEIPASS", None)
    candidates = [
        Path(meipass) / "zeroextract.ico" if meipass else None,
        Path(__file__).resolve().parent.parent.parent / "zeroextract.ico",
        Path(sys.executable).resolve().parent / "zeroextract.ico",
        Path(sys.prefix) / "share" / "zeroextract" / "zeroextract.ico",
    ]
    if site.USER_BASE:
        candidates.append(Path(site.USER_BASE) / "share" / "zeroextract" / "zeroextract.ico")
    for p in candidates:
        if p is not None and p.exists():
            return p
    return None


if HAS_PYSIDE6:
    class _FinderFileOpenHandler(QtCore.QObject):
        """Batch Finder requests, including those delivered during startup."""

        def __init__(self, app: QApplication) -> None:
            super().__init__(app)
            self.paths: list[str] = []
            self.window: ZeroExtractWindow | None = None
            self.timer = QTimer(self)
            self.timer.setInterval(100)
            self.timer.timeout.connect(self._open_pending)
            app.installEventFilter(self)

        def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
            if event.type() != QtCore.QEvent.Type.FileOpen:
                return super().eventFilter(watched, event)
            url = event.url()
            if not url.isEmpty() and not url.isLocalFile():
                return False
            path = event.file() if url.isEmpty() else url.toLocalFile()
            if path and Path(path).is_file():
                self.paths.append(path)
                if not self.timer.isActive():
                    self.timer.start()
                return True
            return False

        def _open_pending(self) -> None:
            window = self.window
            if window is None or window.is_extracting or window.is_checking_archive or window.dialog_open:
                return
            self.timer.stop()
            paths, self.paths = self.paths, []
            window.load_archives(paths, append=window.stack.currentIndex() == 1)
            if window.isMinimized():
                window.showNormal()
            else:
                window.show()
            window.raise_()
            window.activateWindow()

    class _ArchiveDrawing(QWidget):
        """Draw a scalable archive symbol using the current theme."""

        def __init__(self) -> None:
            super().__init__()
            self.setFixedSize(124, 108)
            self.dark = False

        def paintEvent(self, event: QtGui.QPaintEvent) -> None:
            theme = _DARK_THEME if self.dark else _LIGHT_THEME
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            painter.setPen(QtGui.QPen(QtGui.QColor(theme["border"]), 1.5))
            painter.setBrush(QtGui.QColor(theme["drop_active"]))
            painter.drawRoundedRect(QtCore.QRectF(16, 19, 83, 72), 14, 14)
            painter.setBrush(QtGui.QColor(theme["surface"]))
            painter.drawRoundedRect(QtCore.QRectF(30, 11, 82, 72), 12, 12)
            painter.setPen(QtGui.QPen(QtGui.QColor(theme["accent"]), 2.5))
            painter.drawLine(31, 32, 110, 32)
            painter.drawLine(70, 34, 70, 58)
            painter.drawLine(63, 52, 70, 59)
            painter.drawLine(70, 59, 77, 52)
            painter.drawLine(57, 67, 83, 67)



    class _WorkerSignals(QtCore.QObject):
        inspect_done = Signal(list, list, str)
        inspect_err = Signal(str, str)
        log_msg = Signal(str, str)
        status_msg = Signal(str)
        progress = Signal(float, str, str, str)
        space_saved = Signal(object)
        archive_started = Signal(str, str, int, int)
        source_mode = Signal(bool, bool)
        extract_done = Signal(int, str, str, bool, list)
        test_done = Signal(bool, str, str, list, list)
        space_comparison_done = Signal(object, str)

    class _ExtractOptionsDialog(QDialog):
        """Plain-English Extraction Path and Options dialog."""

        def __init__(self, parent: ZeroExtractWindow) -> None:
            super().__init__(parent)
            self.setWindowTitle("Choose Where to Extract")
            self.setMinimumWidth(520)
            self.setModal(True)

            layout = QVBoxLayout(self)
            layout.setSpacing(12)
            layout.setContentsMargins(18, 18, 18, 18)

            title = QLabel("Extract Archive")
            title.setObjectName("SectionTitle")
            layout.addWidget(title)

            dest_lbl = QLabel("Extract files to:")
            layout.addWidget(dest_lbl)

            dest_row = QHBoxLayout()
            self.dest_edit = QLineEdit(parent.dest_edit.text())
            dest_row.addWidget(self.dest_edit, 1)
            browse_btn = QPushButton("Browse...")
            browse_btn.clicked.connect(self._browse)
            dest_row.addWidget(browse_btn)
            layout.addLayout(dest_row)

            warn = QFrame()
            warn.setObjectName("WarningBanner")
            w_lay = QHBoxLayout(warn)
            w_lay.setContentsMargins(10, 8, 10, 8)
            w_lbl = QLabel(
                "ZeroExtract frees space as files extract — original archive parts will shrink "
                "or be removed when finished."
            )
            w_lbl.setWordWrap(True)
            w_lay.addWidget(w_lbl)
            layout.addWidget(warn)

            self.chk_verify = QCheckBox("Verify files before extracting (Recommended)")
            self.chk_verify.setChecked(parent.chk_verify.isChecked())
            self.chk_dry = QCheckBox("Test without changing files")
            self.chk_dry.setChecked(parent.chk_dry.isChecked())
            self.chk_recover = QCheckBox("Fix damaged ZIP")
            self.chk_recover.setChecked(parent.chk_recover.isChecked())
            layout.addWidget(self.chk_verify)
            layout.addWidget(self.chk_dry)
            layout.addWidget(self.chk_recover)

            pwd_row = QHBoxLayout()
            pwd_row.addWidget(QLabel("Password (optional):"))
            self.pwd_edit = QLineEdit(parent.password_value)
            self.pwd_edit.setEchoMode(QLineEdit.Password)
            pwd_row.addWidget(self.pwd_edit, 1)
            layout.addLayout(pwd_row)

            btn_row = QHBoxLayout()
            btn_row.addStretch(1)
            cancel_btn = QPushButton("Cancel")
            cancel_btn.clicked.connect(self.reject)
            ok_btn = QPushButton("Extract Now")
            ok_btn.setObjectName("PrimaryBtn")
            ok_btn.clicked.connect(self._accept)
            btn_row.addWidget(cancel_btn)
            btn_row.addWidget(ok_btn)
            layout.addLayout(btn_row)

        def _browse(self) -> None:
            chosen = QFileDialog.getExistingDirectory(self, "Select Destination Folder", self.dest_edit.text())
            if chosen:
                self.dest_edit.setText(chosen)

        def _accept(self) -> None:
            if not self.dest_edit.text().strip():
                QMessageBox.warning(self, "Destination Required", "Please choose a destination folder.")
                return
            self.accept()

    class ZeroExtractWindow(QMainWindow):
        """Main PySide6 window for ZeroExtract."""

        ARCHIVE_FILTER = (
            "All Supported Archives (*.zip *.zip64 *.z01 *.rar *.r00 *.7z *.001 *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tar.xz *.txz);;"
            "ZIP Archives (*.zip *.zip64 *.z01 *.zip.001);;"
            "RAR Archives (*.rar *.r00);;"
            "7-Zip Archives (*.7z *.001);;"
            "TAR Archives (*.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tar.xz *.txz);;"
            "All Files (*)"
        )

        def __init__(
            self,
            initial_archive: str | None = None,
            open_extract_dialog: bool = False,
            explorer_queue: Any = None,
            initial_keep_archive: bool = False,
        ) -> None:
            super().__init__()
            self.setWindowTitle(f"ZeroExtract v{__version__}")
            self.resize(1000, 690)
            self.setMinimumSize(740, 560)
            self.setAcceptDrops(True)

            icon_p = _resolve_icon_path()
            if icon_p is not None:
                self.setWindowIcon(QIcon(str(icon_p)))

            # State
            self.settings = QtCore.QSettings("ZeroExtract", "ZeroExtract")
            self.theme_preference = self.settings.value("appearance", "system", type=str)
            self.dark_mode = False
            self.last_extract_here = False
            self.last_keep_archive = False
            self.active_archive_retained = False
            self.active_archive_resumable = True
            self.run_destinations: dict[str, str] = {}
            self.last_failed_archive = ""
            self.archive_queue: list[str] = []
            self.current_archive = ""
            self.password_value = ""
            self.current_items: list[_ArchiveItem] = []
            self.current_folder = ""
            self.row_kind_map: list[tuple[str, str]] = []
            self.is_extracting = False
            self.is_checking_archive = False
            self.dialog_open = False
            self.cancel_event = threading.Event()
            self.last_output_dir = ""
            self.active_destination = ""

            # Explorer IPC state
            self.explorer_queue = explorer_queue
            self.active_explorer_req: tuple[str, str, str] | None = None
            self.last_completed_req: dict[tuple[str, str, str], tuple[int, float]] = {}
            self.last_opened_req: dict[tuple[str, str, str], float] = {}
            self._pending_explorer: list[tuple[str, str]] = []

            self.signals = _WorkerSignals()
            self._connect_signals()
            self._build_ui()
            self.keep_archive_check.setChecked(initial_keep_archive)
            self._refresh_theme()
            QApplication.styleHints().colorSchemeChanged.connect(self._refresh_theme)

            if initial_archive and initial_archive.strip():
                self.load_archives([initial_archive], append=False)
                if open_extract_dialog:
                    QTimer.singleShot(150, self.open_extract_to_dialog)
            else:
                self.update_free_space()

            if self.explorer_queue is not None:
                self._explorer_timer = QTimer(self)
                self._explorer_timer.timeout.connect(self._poll_explorer)
                self._explorer_timer.start(150)
                QTimer.singleShot(0, self._poll_explorer)

        def _connect_signals(self) -> None:
            self.signals.inspect_done.connect(self._on_inspect_done)
            self.signals.inspect_err.connect(self._on_inspect_err)
            self.signals.log_msg.connect(self._append_log)
            self.signals.status_msg.connect(self._on_status_msg)
            self.signals.progress.connect(self._on_progress)
            self.signals.space_saved.connect(self._on_space_saved)
            self.signals.archive_started.connect(self._on_archive_started)
            self.signals.source_mode.connect(self._on_source_mode)
            self.signals.extract_done.connect(self._on_extract_done)
            self.signals.test_done.connect(self._on_test_done)
            self.signals.space_comparison_done.connect(self._on_space_comparison_done)

        def _build_ui(self) -> None:
            central = QWidget()
            self.setCentralWidget(central)
            root_layout = QVBoxLayout(central)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)

            # Top header bar
            top_bar = QFrame()
            top_bar.setObjectName("TopBar")
            top_lay = QHBoxLayout(top_bar)
            top_lay.setContentsMargins(24, 12, 24, 12)
            top_lay.setSpacing(10)

            title_lbl = QLabel("ZeroExtract")
            title_lbl.setObjectName("AppTitle")
            mark = QLabel()
            mark.setObjectName("AppMark")
            mark.setAlignment(Qt.AlignCenter)
            mark.setFixedSize(30, 30)
            icon = self.windowIcon()
            if not icon.isNull():
                mark.setPixmap(icon.pixmap(QtCore.QSize(30, 30), self.devicePixelRatioF()))
            else:
                mark.hide()
            top_lay.addWidget(mark)
            top_lay.addWidget(title_lbl)
            top_lay.addStretch(1)

            self.top_free_badge = QLabel("Free Space: --")
            self.top_free_badge.setObjectName("PillBadge")
            self.top_free_badge.hide()
            top_lay.addWidget(self.top_free_badge)

            self.theme_btn = QPushButton("Appearance")
            self.theme_btn.setObjectName("GhostBtn")
            appearance_menu = QtWidgets.QMenu(self.theme_btn)
            self.theme_actions = QtGui.QActionGroup(appearance_menu)
            self.theme_actions.setExclusive(True)
            for key, name in (("system", "Use system theme"), ("light", "Light"), ("dark", "Dark")):
                action = appearance_menu.addAction(name)
                action.setCheckable(True)
                action.setData(key)
                self.theme_actions.addAction(action)
            self.theme_actions.triggered.connect(lambda action: self._set_theme(action.data()))
            self.theme_btn.setMenu(appearance_menu)
            top_lay.addWidget(self.theme_btn)
            root_layout.addWidget(top_bar)

            # Main stacked pages: 0=Hero, 1=Workspace, 2=Progress/Outcome
            self.stack = QStackedWidget()
            self.stack.addWidget(self._build_hero_page())
            self.stack.addWidget(self._build_workspace_page())
            self.stack.addWidget(self._build_progress_page())
            root_layout.addWidget(self.stack, 1)
            self.stack.currentChanged.connect(self._on_page_changed)

            # Collapsible Activity Log Drawer (hidden by default)
            self.log_drawer = QFrame()
            self.log_drawer.setVisible(False)
            log_lay = QVBoxLayout(self.log_drawer)
            log_lay.setContentsMargins(18, 6, 18, 8)
            self.log_view = QPlainTextEdit()
            self.log_view.setReadOnly(True)
            self.log_view.setFixedHeight(130)
            log_lay.addWidget(self.log_view)
            root_layout.addWidget(self.log_drawer)

            # Footer Bar
            footer = QFrame()
            footer.setObjectName("FooterBar")
            foot_lay = QHBoxLayout(footer)
            foot_lay.setContentsMargins(18, 8, 18, 8)
            self.footer_status = QLabel(f"Version {__version__}")
            self.footer_status.setTextFormat(Qt.PlainText)
            self.footer_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.footer_status.setObjectName("MutedLabel")
            foot_lay.addWidget(self.footer_status, 1)

            self.log_toggle_btn = QPushButton("Activity log")
            self.log_toggle_btn.setObjectName("GhostBtn")
            self.log_toggle_btn.setCheckable(True)
            self.log_toggle_btn.clicked.connect(self._toggle_log_drawer)
            foot_lay.addWidget(self.log_toggle_btn)
            root_layout.addWidget(footer)

            # Keyboard shortcuts
            open_act = QAction(self)
            open_act.setShortcut("Ctrl+O")
            open_act.triggered.connect(lambda: self.browse_open(False))
            self.addAction(open_act)

        def _on_page_changed(self, index: int) -> None:
            self.top_free_badge.setVisible(index == 1)

        def _build_hero_page(self) -> QWidget:
            page = QWidget()
            outer = QVBoxLayout(page)
            outer.setContentsMargins(34, 26, 34, 26)
            outer.addStretch(1)

            main = QHBoxLayout()
            main.setSpacing(34)
            intro = QVBoxLayout()
            intro.setSpacing(14)
            intro.setAlignment(Qt.AlignVCenter)
            title = QLabel("Unpack large archives with less free space")
            title.setObjectName("HeroTitle")
            title.setWordWrap(True)
            intro.addWidget(title)

            description = QLabel("ZeroExtract reclaims space from the original archive as it writes your files.")
            description.setObjectName("HeroSubtitle")
            description.setWordWrap(True)
            intro.addWidget(description)
            notice = QLabel("The original archive shrinks during extraction. Keep a backup if you need it.")
            notice.setObjectName("MutedLabel")
            notice.setWordWrap(True)
            intro.addWidget(notice)
            main.addLayout(intro, 1)

            self.drop_zone = QFrame()
            self.drop_zone.setObjectName("DropZone")
            dz_lay = QVBoxLayout(self.drop_zone)
            dz_lay.setAlignment(Qt.AlignCenter)
            dz_lay.setSpacing(12)
            dz_lay.setContentsMargins(24, 28, 24, 28)

            self.archive_drawing = _ArchiveDrawing()
            dz_lay.addWidget(self.archive_drawing, 0, Qt.AlignHCenter)

            drop_title = QLabel("Drop an archive here")
            drop_title.setObjectName("SectionTitle")
            drop_title.setAlignment(Qt.AlignCenter)
            dz_lay.addWidget(drop_title)

            choose_btn = QPushButton("Open archive")
            choose_btn.setObjectName("PrimaryBtn")
            choose_btn.setMinimumWidth(148)
            choose_btn.setToolTip("Open archive (Ctrl+O)")
            choose_btn.clicked.connect(lambda: self.browse_open(False))
            dz_lay.addWidget(choose_btn, 0, Qt.AlignHCenter)

            hint = QLabel("ZIP, RAR, 7z, TAR and split archives")
            hint.setObjectName("MutedLabel")
            hint.setAlignment(Qt.AlignCenter)
            hint.setWordWrap(True)
            dz_lay.addWidget(hint)
            main.addWidget(self.drop_zone, 1)
            outer.addLayout(main)
            outer.addStretch(1)
            return page

        def _build_workspace_page(self) -> QWidget:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(24, 18, 24, 16)
            lay.setSpacing(12)

            # Archive Header Card
            hdr_card = QFrame()
            hdr_card.setObjectName("Card")
            hdr_lay = QVBoxLayout(hdr_card)
            hdr_lay.setContentsMargins(14, 10, 14, 10)
            hdr_lay.setSpacing(6)

            top_row = QHBoxLayout()
            self.arch_name_lbl = QLabel()
            self.arch_name_lbl.setTextFormat(Qt.PlainText)
            self.arch_name_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.arch_name_lbl.setObjectName("SectionTitle")
            top_row.addWidget(self.arch_name_lbl, 1)

            self.volume_badge = QLabel("")
            self.volume_badge.setObjectName("VolumeBadge")
            self.volume_badge.setVisible(False)
            top_row.addWidget(self.volume_badge)

            self.queue_badge = QLabel("")
            self.queue_badge.setObjectName("PillBadge")
            self.queue_badge.setVisible(False)
            top_row.addWidget(self.queue_badge)

            add_btn = QPushButton("Add archives")
            add_btn.setObjectName("GhostBtn")
            add_btn.clicked.connect(lambda: self.browse_open(True))
            top_row.addWidget(add_btn)

            clear_btn = QPushButton("Start over")
            clear_btn.setObjectName("GhostBtn")
            clear_btn.clicked.connect(self.clear_loaded)
            top_row.addWidget(clear_btn)
            hdr_lay.addLayout(top_row)

            self.summary_lbl = QLabel("Inspecting archive...")
            self.summary_lbl.setObjectName("MutedLabel")
            hdr_lay.addWidget(self.summary_lbl)

            # Destination row
            dest_row = QHBoxLayout()
            destination_label = QLabel("Destination")
            hdr_lay.addWidget(destination_label)
            self.dest_edit = QLineEdit()
            self.dest_edit.setAccessibleName("Destination folder")
            self.dest_edit.textChanged.connect(self.dest_edit.setToolTip)
            self.dest_edit.textChanged.connect(self.update_free_space)
            dest_row.addWidget(self.dest_edit, 1)

            browse_dest_btn = QPushButton("Browse")
            browse_dest_btn.clicked.connect(self._browse_dest)
            dest_row.addWidget(browse_dest_btn)

            extract_here_btn = QPushButton("Extract beside archive")
            extract_here_btn.clicked.connect(self.extract_here)
            dest_row.addWidget(extract_here_btn)
            hdr_lay.addLayout(dest_row)

            mode_row = QHBoxLayout()
            self.keep_archive_check = QCheckBox("Keep original archive")
            self.keep_archive_check.setToolTip("Use free disk space for all extracted files.")
            self.keep_archive_check.toggled.connect(lambda _: self._on_dry_run_changed(self.chk_dry.isChecked()))
            mode_row.addWidget(self.keep_archive_check)
            mode_row.addStretch(1)
            self.compare_space_btn = QPushButton("Compare disk space")
            self.compare_space_btn.clicked.connect(self.compare_disk_space)
            mode_row.addWidget(self.compare_space_btn)
            hdr_lay.addLayout(mode_row)

            # Unmistakable In-Place Warning Banner
            warn_banner = self.source_warning = QFrame()
            warn_banner.setObjectName("WarningBanner")
            w_lay = QHBoxLayout(warn_banner)
            w_lay.setContentsMargins(10, 7, 10, 7)
            warn_lbl = QLabel(
                "Archives can shrink as files are extracted. Completed parts may be deleted. "
                "Keep a backup if you need the original."
            )
            warn_lbl.setWordWrap(True)
            w_lay.addWidget(warn_lbl)
            hdr_lay.addWidget(warn_banner)

            # Primary actions + Advanced toggle
            act_row = QHBoxLayout()
            self.extract_btn = QPushButton("Extract files")
            self.extract_btn.setObjectName("PrimaryBtn")
            self.extract_btn.clicked.connect(lambda: self.start_extraction())
            act_row.addWidget(self.extract_btn)

            self.test_btn = QPushButton("Check archive")
            self.test_btn.setToolTip("Check archive integrity without extracting files.")
            self.test_btn.clicked.connect(self.test_archive)
            act_row.addWidget(self.test_btn)

            self.locate_parts_btn = QPushButton("Locate parts")
            self.locate_parts_btn.setToolTip("Find split archive parts in another folder on this drive.")
            self.locate_parts_btn.clicked.connect(self._locate_archive_parts)
            self.locate_parts_btn.hide()
            act_row.addWidget(self.locate_parts_btn)

            self.pwd_btn = QPushButton("Password")
            self.pwd_btn.clicked.connect(self.set_password_dialog)
            act_row.addWidget(self.pwd_btn)

            act_row.addStretch(1)

            self.adv_btn = QPushButton("Advanced ▾")
            self.adv_btn.setObjectName("GhostBtn")
            self.adv_btn.setCheckable(True)
            self.adv_btn.clicked.connect(self._toggle_advanced)
            act_row.addWidget(self.adv_btn)
            hdr_lay.addLayout(act_row)

            # Collapsible Advanced Drawer (Plain-English labels)
            self.adv_drawer = QFrame()
            self.adv_drawer.setVisible(False)
            adv_lay = QtWidgets.QGridLayout(self.adv_drawer)
            adv_lay.setContentsMargins(4, 6, 4, 2)
            adv_lay.setHorizontalSpacing(16)
            adv_lay.setVerticalSpacing(8)

            self.chk_verify = QCheckBox("Verify files before extracting (Recommended)")
            self.chk_verify.setChecked(True)
            self.chk_verify.setToolTip("Checks archive integrity before modifying any files.")

            self.chk_dry = QCheckBox("Test without changing files")
            self.chk_dry.setChecked(False)
            self.chk_dry.setToolTip("Simulates extraction without writing or deleting anything.")

            self.chk_recover = QCheckBox("Fix damaged ZIP")
            self.chk_recover.setChecked(False)
            self.chk_recover.setToolTip("Scans local headers if a ZIP file's central directory is missing.")

            adv_lay.addWidget(self.chk_verify, 0, 0)
            adv_lay.addWidget(self.chk_dry, 0, 1)
            adv_lay.addWidget(self.chk_recover, 1, 0)
            adv_lay.setColumnStretch(2, 1)
            self.chk_dry.toggled.connect(self._on_dry_run_changed)
            hdr_lay.addWidget(self.adv_drawer)

            lay.addWidget(hdr_card)

            # Archive Contents Browser
            browser_bar = QHBoxLayout()
            self.inside_lbl = QLabel("Archive contents")
            self.inside_lbl.setTextFormat(Qt.PlainText)
            self.inside_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.inside_lbl.setObjectName("MutedLabel")
            browser_bar.addWidget(self.inside_lbl, 1)
            self.search_edit = QLineEdit()
            self.search_edit.setPlaceholderText("Find files")
            self.search_edit.setMinimumWidth(136)
            self.search_edit.setAccessibleName("Filter archive contents")
            self.search_edit.setMaximumWidth(260)
            self.search_edit.textChanged.connect(self._refresh_tree)
            browser_bar.addWidget(self.search_edit)
            lay.addLayout(browser_bar)

            self.tree = QTreeWidget()
            self.tree.setHeaderLabels(["Name", "Size", "Packed", "Type"])
            self.tree.setAlternatingRowColors(True)
            self.tree.setRootIsDecorated(False)
            header = self.tree.header()
            header.setSectionResizeMode(0, QHeaderView.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
            self.tree.setAccessibleName("Archive contents")
            self.tree.setMinimumHeight(88)
            self.tree.itemActivated.connect(self._on_tree_double_click)
            lay.addWidget(self.tree, 1)

            return page

        def _build_progress_page(self) -> QWidget:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(24, 18, 24, 16)
            lay.setSpacing(12)

            self.prog_header_lbl = QLabel("Extracting files")
            self.prog_header_lbl.setObjectName("HeroTitle")
            self.prog_header_lbl.setTextFormat(Qt.PlainText)
            self.prog_header_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.prog_header_lbl.setWordWrap(True)
            lay.addWidget(self.prog_header_lbl)

            self.prog_vol_badge = QLabel("")
            self.prog_vol_badge.setObjectName("VolumeBadge")
            progress_context = QHBoxLayout()
            self.run_archive_label = QLabel()
            self.run_archive_label.setTextFormat(Qt.PlainText)
            self.run_archive_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.run_archive_label.setObjectName("MutedLabel")
            progress_context.addWidget(self.run_archive_label, 1)
            self.prog_vol_badge.setVisible(False)
            progress_context.addWidget(self.prog_vol_badge)
            lay.addLayout(progress_context)

            progress_panel = QFrame()
            progress_panel.setObjectName("Card")
            panel = QVBoxLayout(progress_panel)
            panel.setContentsMargins(18, 14, 18, 16)
            panel.setSpacing(10)

            progress_header = QHBoxLayout()
            self.current_file_lbl = QLabel("Preparing your archive")
            self.current_file_lbl.setObjectName("MutedLabel")
            self.current_file_lbl.setTextFormat(Qt.PlainText)
            self.current_file_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            progress_header.addWidget(self.current_file_lbl, 1)
            self.progress_percent = QLabel("0.0%")
            self.progress_percent.setObjectName("MetricValueAccent")
            progress_header.addWidget(self.progress_percent)
            panel.addLayout(progress_header)

            self.progress_bar = QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setTextVisible(False)
            self.progress_bar.setAccessibleName("Extraction progress")
            panel.addWidget(self.progress_bar)

            storage_row = QHBoxLayout()
            storage_row.setSpacing(10)
            self.m_free = self._make_metric_card("Free on destination drive", "--", "MetricValue")
            self.m_saved = self._make_metric_card("Archive space reclaimed", "0 B", "MetricValueAccent")
            self.m_saved[0].setToolTip("Measured reduction in the disk usage of the source archive parts.")
            for card, _label in (self.m_free, self.m_saved):
                storage_row.addWidget(card, 1)
            panel.addLayout(storage_row)

            self.progress_details = QWidget()
            details = QHBoxLayout(self.progress_details)
            details.setContentsMargins(0, 0, 0, 0)
            self.speed_label = QLabel()
            self.eta_label = QLabel()
            for label in (self.speed_label, self.eta_label):
                label.setObjectName("MutedLabel")
                details.addWidget(label)
            details.addStretch(1)

            self.pause_btn = QPushButton("Pause and resume later")
            self.pause_btn.clicked.connect(self.on_cancel_clicked)
            details.addWidget(self.pause_btn)
            panel.addWidget(self.progress_details)
            lay.addWidget(progress_panel)

            self.outcome_card = QFrame()
            self.outcome_card.setObjectName("OutcomeCard")
            self.outcome_card.setVisible(False)
            oc_lay = QVBoxLayout(self.outcome_card)
            oc_lay.setContentsMargins(18, 16, 18, 16)
            oc_lay.setSpacing(10)

            self.outcome_title = QLabel("")
            self.outcome_title.setObjectName("SectionTitle")
            oc_lay.addWidget(self.outcome_title)

            self.outcome_body = QLabel("")
            self.outcome_body.setWordWrap(True)
            self.outcome_body.setTextFormat(Qt.PlainText)
            oc_lay.addWidget(self.outcome_body)

            oc_btns = QHBoxLayout()
            self.open_folder_btn = QPushButton("Open output folder")
            self.open_folder_btn.setObjectName("PrimaryBtn")
            self.open_folder_btn.clicked.connect(self._open_last_output)
            oc_btns.addWidget(self.open_folder_btn)

            self.resume_btn = QPushButton("Resume extraction")
            self.resume_btn.setObjectName("PrimaryBtn")
            self.resume_btn.clicked.connect(self._resume_extraction)
            oc_btns.addWidget(self.resume_btn)

            self.view_log_err_btn = QPushButton("View activity log")
            self.view_log_err_btn.clicked.connect(self._show_log_drawer)
            oc_btns.addWidget(self.view_log_err_btn)

            self.back_btn = QPushButton("Back to archive")
            self.back_btn.clicked.connect(self._back_to_archive)
            oc_btns.addWidget(self.back_btn)

            self.another_btn = QPushButton("Open another archive")
            self.another_btn.clicked.connect(self._open_another_archive)
            oc_btns.addWidget(self.another_btn)
            oc_btns.addStretch(1)

            oc_lay.addLayout(oc_btns)
            lay.addWidget(self.outcome_card)
            lay.addStretch(1)
            return page

        def _make_metric_card(self, title: str, initial: str, val_obj_name: str) -> tuple[QFrame, QLabel]:
            card = QFrame()
            card.setObjectName("MetricCard")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(12, 10, 12, 10)
            c_lay.setSpacing(4)
            t_lbl = QLabel(title)
            t_lbl.setObjectName("MetricTitle")
            v_lbl = QLabel(initial)
            v_lbl.setObjectName(val_obj_name)
            c_lay.addWidget(t_lbl)
            c_lay.addWidget(v_lbl)
            return card, v_lbl

        # --- Theme & Toggles ---
        def _refresh_theme(self) -> None:
            dark_system = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
            self.dark_mode = self.theme_preference == "dark" or (self.theme_preference == "system" and dark_system)
            self.setStyleSheet(_build_stylesheet(self.dark_mode))
            self.archive_drawing.dark = self.dark_mode
            self.archive_drawing.update()
            for action in self.theme_actions.actions():
                action.setChecked(action.data() == self.theme_preference)

        def _set_theme(self, preference: str) -> None:
            self.theme_preference = preference
            self.settings.setValue("appearance", preference)
            self._refresh_theme()

        def _on_dry_run_changed(self, dry_run: bool) -> None:
            self.extract_btn.setText("Run test" if dry_run else "Extract files")
            self.source_warning.setVisible(not dry_run and not self.keep_archive_check.isChecked())

        def _toggle_advanced(self) -> None:
            vis = self.adv_btn.isChecked()
            self.adv_drawer.setVisible(vis)
            self.adv_btn.setText("Advanced ▴" if vis else "Advanced ▾")

        def _toggle_log_drawer(self) -> None:
            self.log_drawer.setVisible(self.log_toggle_btn.isChecked())

        def _show_log_drawer(self) -> None:
            self.log_toggle_btn.setChecked(True)
            self.log_drawer.setVisible(True)

        # --- Drag & Drop ---
        def _accept_archive_drop(self, event: QDropEvent) -> list[str]:
            if self.is_extracting or not (event.possibleActions() & Qt.DropAction.CopyAction):
                event.ignore()
                return []

            paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
            if paths:
                # Keep the source in place until the user confirms extraction.
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
            else:
                event.ignore()
            return paths

        def dragEnterEvent(self, event: QDragEnterEvent) -> None:
            if self._accept_archive_drop(event):
                self.drop_zone.setProperty("dragActive", True)
                self.drop_zone.style().unpolish(self.drop_zone)
                self.drop_zone.style().polish(self.drop_zone)

        def dragMoveEvent(self, event: QDragMoveEvent) -> None:
            self._accept_archive_drop(event)

        def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
            self.drop_zone.setProperty("dragActive", False)
            self.drop_zone.style().unpolish(self.drop_zone)
            self.drop_zone.style().polish(self.drop_zone)

        def dropEvent(self, event: QDropEvent) -> None:
            self.drop_zone.setProperty("dragActive", False)
            self.drop_zone.style().unpolish(self.drop_zone)
            self.drop_zone.style().polish(self.drop_zone)
            paths = self._accept_archive_drop(event)
            if paths:
                self.load_archives(paths, append=False)

        # --- Archive Loading & Inspection ---
        def _norm_path(self, raw: str) -> str:
            if sys.platform == "win32":
                return normalize_windows_path(raw)
            return raw.strip().strip('"').strip("'")

        def update_free_space(self) -> None:
            target = (
                self.active_destination if self.stack.currentIndex() == 2 else self.dest_edit.text().strip()
            ) or self.current_archive
            if not target:
                self.top_free_badge.setText("Free Space: --")
                self.m_free[1].setText("--")
                return
            try:
                mon = HeadroomMonitor()
                p = Path(target)
                while not p.exists() and p.parent != p:
                    p = p.parent
                if p.exists():
                    free_str = _format_bytes_human(mon.get_free_space(p))
                    self.top_free_badge.setText(f"Free Space: {free_str}")
                    self.m_free[1].setText(free_str)
            except Exception:
                self.top_free_badge.setText("Free Space: --")
                self.m_free[1].setText("--")

        def load_archives(self, paths: list[str], append: bool = False, preview: bool = True) -> None:
            if self.is_extracting:
                return
            cleaned = [self._norm_path(p) for p in paths if p and p.strip()]
            cleaned = [p for p in cleaned if Path(p).exists()]
            if not cleaned:
                return

            if append:
                combined = deduplicate_archive_inputs(self.archive_queue + cleaned)
                self.archive_queue = list(combined)
            else:
                self.archive_queue = list(deduplicate_archive_inputs(cleaned))

            primary = self.archive_queue[0]
            self.current_archive = primary
            self.locate_parts_btn.setVisible(_split_part_family(Path(primary)) is not None)
            self.arch_name_lbl.setText(Path(primary).name)
            self.arch_name_lbl.setToolTip(primary)

            if len(self.archive_queue) > 1:
                self.queue_badge.setText(f"{len(self.archive_queue)} archives queued")
                self.queue_badge.setToolTip("\n".join(Path(path).name for path in self.archive_queue))
                self.queue_badge.setVisible(True)
            else:
                self.queue_badge.setVisible(False)

            if not self.dest_edit.text().strip() or not append:
                self.dest_edit.setText(str(_archive_output_dir(primary)))
                self.dest_edit.setCursorPosition(0)

            self.stack.setCurrentIndex(1)
            self.update_free_space()
            if preview:
                self._inspect_in_background(primary)
            else:
                self._reset_archive_preview()

        def _reset_archive_preview(self) -> None:
            self.current_items = []
            self.current_folder = ""
            self.search_edit.clear()
            self._refresh_tree()
            self.summary_lbl.setText("Archive contents have not been read.")
            self.volume_badge.hide()
            self.prog_vol_badge.hide()

        def _inspect_in_background(self, arch_path_str: str) -> None:
            self.footer_status.setText(f"Reading '{Path(arch_path_str).name}'...")
            self.summary_lbl.setText("Inspecting archive contents...")
            pwd = self.password_value or None

            def _worker() -> None:
                try:
                    items, volumes = _inspect_archive_entries(arch_path_str, password=pwd)
                    self.signals.inspect_done.emit(items, volumes, arch_path_str)
                except Exception as exc:
                    self.signals.inspect_err.emit(str(exc), arch_path_str)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_inspect_done(self, items: list, volumes: list, arch_path_str: str) -> None:
            if arch_path_str != self.current_archive:
                return
            self.current_items = items
            self.current_folder = ""
            self.search_edit.setText("")
            total_sz = sum(i.size for i in items if not i.is_dir)
            total_pk = sum(i.packed_size for i in items if not i.is_dir)
            file_cnt = sum(1 for i in items if not i.is_dir)

            if len(volumes) > 1:
                badge = f"{len(volumes)} parts"
                self.volume_badge.setText(badge)
                self.volume_badge.setToolTip("Completed parts may be deleted during extraction.")
                self.volume_badge.setVisible(True)
                self.prog_vol_badge.setText(badge)
                self.prog_vol_badge.setVisible(True)
            else:
                self.volume_badge.setVisible(False)
                self.prog_vol_badge.setVisible(False)

            self.summary_lbl.setText(
                f"{file_cnt} files  •  {_format_bytes_human(total_sz)} unpacked  •  {_format_bytes_human(total_pk)} packed"
            )
            if self.stack.currentIndex() == 1 and not self.is_checking_archive:
                self.footer_status.setText("Ready to extract")
            self._refresh_tree()

        def _on_inspect_err(self, err: str, arch_path_str: str) -> None:
            if arch_path_str != self.current_archive:
                return
            self.current_items = []
            self.current_folder = ""
            self.volume_badge.setVisible(False)
            if err.startswith(("Missing initial volume", "Gap detected in split volumes", "Missing final split volume")):
                self.summary_lbl.setText("Archive parts are missing. Use Locate parts to find them on this drive.")
            else:
                self.summary_lbl.setText("Preview unavailable. Open the activity log for details.")
            if self.stack.currentIndex() == 1 and not self.is_checking_archive:
                self.footer_status.setText("Archive preview unavailable")
            self._append_log("INFO", f"Preview skipped for {Path(arch_path_str).name}: {err}")
            self._refresh_tree()

        def _refresh_tree(self) -> None:
            self.tree.clear()
            self.row_kind_map.clear()
            rows = _build_folder_view(self.current_items, self.current_folder, self.search_edit.text())
            for kind, disp_name, sz_str, pk_str, type_str, _is_dir in rows:
                icon_kind = {"up": QtWidgets.QStyle.SP_ArrowUp, "dir": QtWidgets.QStyle.SP_DirIcon,
                             "file": QtWidgets.QStyle.SP_FileIcon}[kind]
                item = QTreeWidgetItem([disp_name, sz_str, pk_str, type_str])
                item.setIcon(0, self.style().standardIcon(icon_kind))
                self.tree.addTopLevelItem(item)
                self.row_kind_map.append((kind, disp_name))
            loc = f"/{self.current_folder}" if self.current_folder else "/"
            self.inside_lbl.setText(f"Archive contents  /  {self.current_folder}" if self.current_folder else "Archive contents")
            self.inside_lbl.setToolTip(loc)

        def _on_tree_double_click(self, item: QTreeWidgetItem, _col: int) -> None:
            idx = self.tree.indexOfTopLevelItem(item)
            if idx < 0 or idx >= len(self.row_kind_map):
                return
            kind, disp_name = self.row_kind_map[idx]
            if kind == "up":
                self.current_folder = self.current_folder.rsplit("/", 1)[0] if "/" in self.current_folder else ""
                self._refresh_tree()
            elif kind == "dir":
                self.current_folder = f"{self.current_folder}/{disp_name}" if self.current_folder else disp_name
                self._refresh_tree()

        # --- Actions ---
        def browse_open(self, append: bool = False) -> None:
            if self.is_extracting:
                return
            title = "Add Archives to Queue" if append else "Choose Archive"
            files, _ = QFileDialog.getOpenFileNames(self, title, "", self.ARCHIVE_FILTER)
            if files:
                self.load_archives(files, append=append)

        def _browse_dest(self) -> None:
            chosen = QFileDialog.getExistingDirectory(self, "Select Destination Folder", self.dest_edit.text())
            if chosen:
                self.dest_edit.setText(chosen)
                self.dest_edit.setCursorPosition(0)

        def _open_another_archive(self) -> None:
            self.clear_loaded()
            self.browse_open()

        def clear_loaded(self) -> None:
            if self.is_extracting:
                return
            self.archive_queue.clear()
            self.current_archive = ""
            self.current_items = []
            self.current_folder = ""
            self.dest_edit.setText("")
            self.search_edit.setText("")
            self.volume_badge.setVisible(False)
            self.prog_vol_badge.setVisible(False)
            self.queue_badge.setVisible(False)
            self.tree.clear()
            self.stack.setCurrentIndex(0)
            self.footer_status.setText(f"Version {__version__}")
            self.update_free_space()

        def set_password_dialog(self) -> None:
            text, ok = QInputDialog.getText(
                self,
                "Archive Password",
                "Enter password for encrypted archives (leave blank to clear):",
                QLineEdit.Password,
                self.password_value,
            )
            if ok:
                self.password_value = text
                self.pwd_btn.setText("Password ✓" if text else "Password")
                if self.current_archive:
                    self._inspect_in_background(self.current_archive)

        def open_extract_to_dialog(self) -> None:
            if self.is_extracting or self.dialog_open:
                return
            if not self.current_archive and not self.archive_queue:
                QMessageBox.information(self, "Choose Archive", "Drop or choose an archive first.")
                return
            self.dialog_open = True
            dlg = _ExtractOptionsDialog(self)
            res = dlg.exec()
            self.dialog_open = False
            if res == QDialog.Accepted:
                self.chk_verify.setChecked(dlg.chk_verify.isChecked())
                self.chk_dry.setChecked(dlg.chk_dry.isChecked())
                self.chk_recover.setChecked(dlg.chk_recover.isChecked())
                self.password_value = dlg.pwd_edit.text()
                self.pwd_btn.setText("Password ✓" if self.password_value else "Password")
                if self.active_explorer_req is not None and self.active_explorer_req[0] == "dialog":
                    self.last_opened_req[self.active_explorer_req] = time.time()
                self.start_extraction(dest_override=dlg.dest_edit.text().strip())
            else:
                if self.active_explorer_req is not None and self.active_explorer_req[0] == "dialog":
                    self.last_opened_req[self.active_explorer_req] = time.time()
                    self.active_explorer_req = None

        def extract_here(self) -> None:
            if not self.current_archive and not self.archive_queue:
                return
            target = self.archive_queue[0] if self.archive_queue else self.current_archive
            parent_dir = str(Path(target).resolve().parent)
            self.start_extraction(dest_override=parent_dir, extract_here=True)

        def _locate_archive_parts(self) -> None:
            if self.is_extracting or self.is_checking_archive or self.dialog_open or not self.current_archive:
                return
            archive = Path(self.current_archive).resolve()
            self.dialog_open = True
            moved = []
            try:
                files, _ = QFileDialog.getOpenFileNames(
                    self, "Locate archive parts", str(archive.parent), "All files (*)",
                )
                if not files:
                    return
                moves = _plan_part_moves(archive, files)
                if not moves:
                    QMessageBox.information(self, "Parts already together", "The selected parts are already beside the archive.")
                    return

                review = QMessageBox(self)
                review.setWindowTitle("Move archive parts")
                review.setTextFormat(Qt.PlainText)
                review.setText(f"Move {len(moves)} selected archive part(s) beside {archive.name}?")
                review.setInformativeText(
                    f"The files will move from their current folders to {archive.parent}. "
                    "ZeroExtract will check the archive after the move."
                )
                review.setDetailedText("\n\n".join(f"{src} → {dst}" for src, dst in moves))
                cancel = review.addButton(QMessageBox.Cancel)
                move_btn = review.addButton("Move and check", QMessageBox.AcceptRole)
                review.setDefaultButton(cancel)
                review.setEscapeButton(cancel)
                review.exec()
                if review.clickedButton() is not move_btn:
                    return

                for source, destination in _plan_part_moves(archive, files):
                    _move_archive_part(source, destination)
                    moved.append((source, destination))
            except (OSError, ValueError) as exc:
                remaining = []
                for source, destination in reversed(moved):
                    try:
                        _move_archive_part(destination, source)
                    except OSError:
                        remaining.append(str(destination))
                details = str(exc)
                if remaining:
                    details += "\n\nThese parts remain beside the archive:\n" + "\n".join(remaining)
                QMessageBox.warning(self, "Could not move archive parts", details)
                return
            finally:
                self.dialog_open = False

            # Refresh the queue so selected volumes collapse to one archive.
            self.load_archives(self.archive_queue or [str(archive)], append=True)
            self.chk_verify.setChecked(True)
            self.test_archive()

        def compare_disk_space(self) -> None:
            if self.is_extracting or self.is_checking_archive or not self.current_archive:
                return

            archive = self.current_archive
            destination = self.dest_edit.text().strip()
            password = self.password_value or None
            recover = self.chk_recover.isChecked()
            self.compare_space_btn.setEnabled(False)
            self.footer_status.setText("Estimating disk space needed…")

            def _estimate() -> None:
                lines = []
                for keep, title in ((False, "Reclaim archive space"), (True, "Keep original archive")):
                    try:
                        report = run_gui_preflight(
                            archive, output_dir=destination or None, password=password,
                            no_verify=True, recover=recover, keep_archive=keep,
                        )
                    except (OSError, ValueError) as exc:
                        lines.append(f"{title} — {exc}")
                        continue
                    if not keep and report.reclamation_mode == "retain_source" and report.filesystem_budgets:
                        lines.append(f"{title} — unavailable for this archive")
                    elif report.filesystem_budgets:
                        for budget in report.filesystem_budgets:
                            required = _format_bytes_human(budget.required_bytes)
                            available = _format_bytes_human(budget.available_bytes)
                            label = f" on {budget.filesystem}" if len(report.filesystem_budgets) > 1 else ""
                            shortage = max(0, budget.required_bytes - budget.available_bytes)
                            note = f" · short by {_format_bytes_human(shortage)}" if shortage else ""
                            lines.append(f"{title}{label} — {required} needed · {available} free{note}")
                        if not report.ok and report.first_over_budget is None and report.errors:
                            lines.append(report.errors[0])
                    else:
                        lines.append(f"{title} — {report.errors[0] if report.errors else 'estimate unavailable'}")
                self.signals.space_comparison_done.emit(
                    (archive, destination, password, recover), "\n".join(lines),
                )

            threading.Thread(target=_estimate, daemon=True).start()

        def _on_space_comparison_done(self, selection: tuple, comparison: str) -> None:
            self.compare_space_btn.setEnabled(True)
            if self.is_extracting or self.is_checking_archive:
                return
            current_selection = (
                self.current_archive, self.dest_edit.text().strip(),
                self.password_value or None, self.chk_recover.isChecked(),
            )
            if selection != current_selection:
                self.footer_status.setText("Disk space estimate skipped because the selection changed.")
                return
            self.footer_status.setText("Disk space estimate ready.")
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Disk space needed")
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(comparison)
            dialog.exec()

        def test_archive(self) -> None:
            if self.is_extracting or self.is_checking_archive or not self.current_archive:
                return
            self.is_checking_archive = True
            self.test_btn.setEnabled(False)
            self.extract_btn.setEnabled(False)
            self.locate_parts_btn.setEnabled(False)
            arch_p = self.current_archive
            out_p = self.dest_edit.text().strip() or None
            pwd_val = self.password_value or None
            use_recover = self.chk_recover.isChecked()
            keep_archive = self.keep_archive_check.isChecked()
            self.footer_status.setText(f"Checking '{Path(arch_p).name}'...")

            def _worker() -> None:
                try:
                    report = run_gui_preflight(
                        arch_p,
                        output_dir=out_p,
                        password=pwd_val,
                        no_verify=False,
                        recover=use_recover,
                        check_output_collisions=False,
                        keep_archive=keep_archive,
                    )
                except (OSError, ValueError) as exc:
                    self.signals.test_done.emit(False, arch_p, "Archive check failed.", [], [str(exc)])
                    return
                self.signals.test_done.emit(
                    report.ok,
                    arch_p,
                    report.format_summary(),
                    list(report.warnings),
                    list(report.errors),
                )

            threading.Thread(target=_worker, daemon=True).start()

        def _on_test_done(self, ok: bool, arch_p: str, summary: str, warnings: list, errors: list) -> None:
            self.is_checking_archive = False
            self.test_btn.setEnabled(True)
            self.extract_btn.setEnabled(True)
            self.locate_parts_btn.setEnabled(True)
            if self.current_archive != arch_p:
                return
            for w in warnings:
                self._append_log("INFO", w)
            self._append_log("INFO", summary)
            name = Path(arch_p).name
            if ok:
                self.footer_status.setText(f"Check passed: '{name}' is healthy.")
                QMessageBox.information(self, "Archive Check Passed", f"'{name}' is intact and ready to extract.\n\n{summary}")
            else:
                err_text = "\n".join(errors)
                self.footer_status.setText(f"Check found issues in '{name}'.")
                self._append_log("ERROR", err_text)
                QMessageBox.warning(self, "Archive Check Failed", f"{_friendly_error_message(err_text)}\n\nDetails:\n{err_text}")

        def _confirm_extraction(
            self, targets: list[str], destination: str, extract_here: bool, job_folders: list[str] | None = None,
        ) -> bool:
            destinations = (
                list(dict.fromkeys(str(Path(path).resolve().parent) for path in targets))
                if extract_here else list(dict.fromkeys(job_folders or [destination]))
            )
            first_extraction = not self.settings.value("confirmed_in_place", False, type=bool)
            existing_destination = extract_here or any(Path(folder).is_dir() for folder in destinations)
            if not (first_extraction or existing_destination or self.active_explorer_req is not None):
                return True

            dialog = QMessageBox(self)
            dialog.setWindowTitle("Review extraction")
            dialog.setIcon(QMessageBox.Warning)
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText("Extract into an existing folder?" if existing_destination else "Extract files and reclaim space?")
            archive = Path(targets[0]).name if len(targets) == 1 else f"{len(targets)} archives"
            folder = destinations[0] if len(destinations) == 1 else f"{len(destinations)} folders beside the archives"
            description = (
                f"Archive: {archive}\nDestination: {folder}\n\n"
                "Archives can shrink as files are extracted. Completed parts may be deleted. "
                "Keep a backup if you need the original."
            )
            if existing_destination:
                description += "\n\nIf a file already exists at a destination path, extraction stops."
            dialog.setInformativeText(description)
            if len(targets) > 1:
                dialog.setDetailedText("\n".join(targets) + "\n\n" + "\n".join(destinations))
            cancel = dialog.addButton(QMessageBox.Cancel)
            extract = dialog.addButton("Extract files", QMessageBox.AcceptRole)
            dialog.setDefaultButton(cancel)
            dialog.setEscapeButton(cancel)
            self.dialog_open = True
            try:
                dialog.exec()
            finally:
                self.dialog_open = False
            accepted = dialog.clickedButton() is extract
            if accepted and first_extraction:
                self.settings.setValue("confirmed_in_place", True)
            return accepted

        def _back_to_archive(self) -> None:
            if not self.last_failed_archive:
                self.stack.setCurrentIndex(1)
                return
            targets = list(self.run_destinations)
            remaining = targets[targets.index(self.last_failed_archive):]
            self.load_archives(remaining, append=False)
            self.dest_edit.setText(self.run_destinations[self.last_failed_archive])

        def _resume_extraction(self) -> None:
            self.start_extraction(extract_here=self.last_extract_here, resume=True)

        def start_extraction(
            self, dest_override: str | None = None, extract_here: bool = False, *, resume: bool = False,
        ) -> None:
            if self.is_extracting or self.is_checking_archive or self.dialog_open:
                return
            targets = list(self.archive_queue) if self.archive_queue else ([self.current_archive] if self.current_archive else [])
            targets = [t for t in targets if t]
            if not targets:
                return

            for t in targets:
                if not Path(t).exists():
                    QMessageBox.critical(self, "File Not Found", f"Archive file does not exist:\n{t}")
                    return

            default_destination = _archive_output_dir(targets[0]).resolve()
            requested = dest_override or self.dest_edit.text().strip() or str(default_destination)
            if extract_here:
                destinations = {path: str(Path(path).resolve().parent) for path in targets}
            elif resume:
                destinations = {path: self.run_destinations.get(path, requested) for path in targets}
            elif not dest_override and Path(requested).resolve() == default_destination:
                destinations = {path: str(_archive_output_dir(path).resolve()) for path in targets}
            else:
                destinations = dict.fromkeys(targets, requested)
            destination = destinations[targets[0]]
            is_dry = self.chk_dry.isChecked()
            keep_archive = self.last_keep_archive if resume else self.keep_archive_check.isChecked()
            if not is_dry and not resume and not keep_archive and not self._confirm_extraction(
                targets, destination, extract_here, list(destinations.values()),
            ):
                return
            self.dest_edit.setText(destination)
            self.update_free_space()

            if not self.password_value and self.chk_verify.isChecked():
                probe = run_gui_preflight(
                    targets[0],
                    output_dir=None if extract_here else (self.dest_edit.text().strip() or None),
                    extract_here=extract_here,
                    no_verify=True,
                    recover=self.chk_recover.isChecked(),
                    check_output_collisions=False,
                    keep_archive=keep_archive,
                )
                if not probe.ok and any("password" in e.lower() or "encrypted" in e.lower() for e in probe.errors):
                    pwd, ok = QInputDialog.getText(
                        self,
                        "Password Required",
                        f"'{Path(targets[0]).name}' is password-protected.\nEnter password:",
                        QLineEdit.Password,
                    )
                    if not ok:
                        return
                    self.password_value = pwd

            self.cancel_event.clear()
            self.is_extracting = True
            self.run_destinations = destinations
            self.last_failed_archive = ""
            self.last_output_dir = destination
            self.last_extract_here = extract_here
            self.last_keep_archive = keep_archive
            self.active_destination = destination

            self.prog_header_lbl.setText("Testing archive" if is_dry else "Extracting files")
            self.progress_percent.setText("0.0%")
            self.m_saved[1].setText("—" if is_dry else "0 B")
            self.speed_label.setText("Speed: —")
            self.eta_label.setText("Time remaining: —")
            self.progress_bar.setValue(0)
            self.run_archive_label.setText(Path(targets[0]).name)
            self.current_file_lbl.setText("Checking archive and available space")
            self.progress_details.show()
            self._on_source_mode(keep_archive, not keep_archive)
            self.pause_btn.setEnabled(True)
            self.footer_status.setText("Testing archive…" if is_dry else "Preparing extraction…")
            self.outcome_card.setVisible(False)
            self.stack.setCurrentIndex(2)
            self.update_free_space()

            threading.Thread(
                target=self._extraction_worker,
                args=(destinations, extract_here, self.password_value or None,
                      is_dry, not self.chk_verify.isChecked(), self.chk_recover.isChecked(), keep_archive),
                daemon=True,
            ).start()

        def _extraction_worker(
            self, destinations: dict[str, str], use_extract_here: bool, pwd_val: str | None,
            is_dry: bool, no_ver: bool, use_recover: bool, keep_archive: bool,
        ) -> None:
            from zeroextract.cli.main import extract_single_archive

            signals = self.signals
            dry_summaries: list[str] = []
            error_messages: list[str] = []

            reclaimed = 0
            measurement_available = True

            class GuiUI(TerminalUI):
                def render_info(self, msg: str) -> None:
                    signals.log_msg.emit("INFO", msg)
                    if msg.startswith("[Preflight]") or msg.startswith("First budget-exceeding point:"):
                        dry_summaries.append(msg)
                    signals.status_msg.emit(msg)

                def render_error(self, msg: str) -> None:
                    signals.log_msg.emit("ERROR", msg)
                    error_messages.append(msg)
                    signals.status_msg.emit(f"Error: {msg}")

                def render_progress(
                    self,
                    current_bytes: int,
                    total_bytes: int,
                    current_member: str = "",
                    speed: float = 0.0,
                    eta: float = 0.0,
                    force: bool = False,
                ) -> None:
                    pct = (current_bytes / total_bytes * 100.0) if total_bytes > 0 else 100.0
                    spd_str, eta_str = self.progress_metrics(current_bytes, total_bytes, speed, eta)
                    member_note = f"Extracting: {Path(current_member).name}" if current_member else ""
                    signals.progress.emit(pct, spd_str, eta_str, member_note)

            final_code = 0
            last_arch = next(iter(destinations))
            last_destination = destinations[last_arch]

            try:
                for idx, (arch_p, destination) in enumerate(destinations.items()):
                    last_arch, last_destination = arch_p, destination
                    if self.cancel_event.is_set():
                        final_code = 130
                        break
                    gui_ui = GuiUI(quiet=False)
                    signals.archive_started.emit(arch_p, destination, idx + 1, len(destinations))
                    if len(destinations) > 1:
                        signals.log_msg.emit("INFO", f"Processing archive {idx + 1}/{len(destinations)}: {Path(arch_p).name}")
                    read_usage = _archive_disk_usage_reader(arch_p) if not is_dry else lambda: None
                    before = read_usage()
                    sampled_at = time.monotonic()

                    def sample_reclaimed(force: bool = False) -> int | None:
                        nonlocal sampled_at
                        now = time.monotonic()
                        if not force and now - sampled_at < 0.3:
                            return None
                        sampled_at = now
                        current = read_usage()
                        if before is None or current is None:
                            signals.space_saved.emit(None)
                            return None
                        change = max(0, before - current)
                        signals.space_saved.emit(reclaimed + change if measurement_available else None)
                        return change

                    code = extract_single_archive(
                        archive_path_str=arch_p,
                        output_dir_str=None if use_extract_here else destination,
                        dry_run=is_dry,
                        no_verify=no_ver,
                        chunk_size=1048576,
                        min_headroom=10 * 1024 * 1024,
                        ui=gui_ui,
                        password=pwd_val,
                        cancel_event=self.cancel_event,
                        on_space_saved=None if is_dry else lambda _delta: sample_reclaimed(),
                        recover=use_recover,
                        extract_here=use_extract_here,
                        keep_archive=keep_archive,
                        on_preflight_complete=lambda report: signals.source_mode.emit(
                            report.reclamation_mode == "retain_source", bool(report.journal_path),
                        ),
                    )
                    if not is_dry:
                        change = sample_reclaimed(force=True)
                        if change is None:
                            measurement_available = False
                        else:
                            reclaimed += change
                    if code != 0:
                        final_code = code
                        break
            except Exception as exc:
                final_code = 1
                error_messages.append(str(exc))
                signals.log_msg.emit("ERROR", str(exc))

            detail_list = dry_summaries if is_dry and final_code == 0 else error_messages
            signals.extract_done.emit(final_code, last_arch, last_destination, is_dry, detail_list)

        def on_cancel_clicked(self) -> None:
            if not self.is_extracting:
                return
            self.cancel_event.set()
            self.pause_btn.setEnabled(False)
            resumable = self.active_archive_resumable
            self.footer_status.setText("Pausing and saving your place…" if resumable else "Stopping extraction…")

        # --- Signal Slots ---
        def _append_log(self, level: str, message: str) -> None:
            self.log_view.appendPlainText(f"[{level}] {message}")

        def _on_status_msg(self, msg: str) -> None:
            if not self.cancel_event.is_set():
                self.footer_status.setText(msg)

        def _on_archive_started(self, archive: str, destination: str, index: int, total: int) -> None:
            name = Path(archive).name
            self.run_archive_label.setText(f"{index} of {total}   {name}" if total > 1 else name)
            self.run_archive_label.setToolTip(archive)
            if index > 1:
                self.prog_vol_badge.hide()
            self.active_destination = destination
            self.current_file_lbl.setText("Checking archive and available space")
            self.progress_bar.setValue(0)
            self.progress_percent.setText("0.0%")
            self.speed_label.setText("Speed: —")
            self.eta_label.setText("Time remaining: —")
            self.update_free_space()

        def _on_progress(self, pct: float, spd_str: str, eta_str: str, member_note: str) -> None:
            val = max(0, min(100, int(round(pct))))
            self.progress_bar.setValue(val)
            self.progress_percent.setText(f"{pct:.1f}%")
            self.speed_label.setText(f"Speed: {spd_str}")
            self.eta_label.setText(f"Time remaining: {eta_str}")
            if member_note:
                self.current_file_lbl.setText(member_note)
                if not self.cancel_event.is_set() and "preflight" in self.footer_status.text().lower():
                    self.footer_status.setText("Extracting files")

        def _on_source_mode(self, retained: bool, resumable: bool) -> None:
            self.active_archive_retained = retained
            self.active_archive_resumable = resumable
            self.pause_btn.setText("Pause extraction" if resumable else "Stop extraction")

        def _on_space_saved(self, total_saved: int | None) -> None:
            self.m_saved[1].setText(_format_bytes_human(total_saved) if total_saved is not None else "—")
            self.update_free_space()

        def _on_extract_done(
            self,
            final_code: int,
            last_arch: str,
            out_p: str,
            is_dry: bool,
            details: list,
        ) -> None:
            if self.active_explorer_req is not None:
                self.last_completed_req[self.active_explorer_req] = (final_code, time.time())
                self.active_explorer_req = None
            self.is_extracting = False
            self.cancel_event.clear()
            self.progress_details.hide()
            self.current_file_lbl.clear()
            self.last_output_dir = out_p
            self.active_destination = out_p
            self.update_free_space()

            self.outcome_card.setVisible(True)
            self.open_folder_btn.setVisible(False)
            self.resume_btn.setVisible(False)
            self.view_log_err_btn.setVisible(False)
            self.back_btn.setVisible(False)
            self.another_btn.setVisible(True)

            if final_code == 0:
                self.progress_bar.setValue(100)
                self.progress_percent.setText("100.0%")
                if is_dry:
                    self.prog_header_lbl.setText("Test complete")
                    self.outcome_title.setText("No files changed")
                    summary = "\n".join(details) if details else "Archive verified. Zero files written or modified."
                    self.outcome_body.setText(summary)
                    self.back_btn.setVisible(True)
                    self.footer_status.setText("Dry-run test passed.")
                else:
                    self.prog_header_lbl.setText("Extraction complete")
                    self.outcome_title.setText("Your files are ready")
                    multiple_folders = len(set(self.run_destinations.values())) > 1
                    label = "Last output folder" if multiple_folders else "Output folder"
                    message = f"{label}: {out_p}"
                    if self.last_keep_archive or (len(self.run_destinations) == 1 and self.active_archive_retained):
                        message += "\nOriginal archive kept."
                    self.outcome_body.setText(message)
                    self.open_folder_btn.setVisible(True)
                    self.footer_status.setText("Extraction complete")
            elif final_code == 130 and self.active_archive_retained and not self.active_archive_resumable:
                self.last_failed_archive = last_arch if last_arch in self.run_destinations else ""
                self.prog_header_lbl.setText("Extraction stopped")
                self.outcome_title.setText("Original archive kept")
                self.outcome_body.setText("Files that finished remain in the destination. Choose a new folder to extract again.")
                self.back_btn.setVisible(True)
                self.footer_status.setText("Extraction stopped")
            elif final_code == 130:
                if last_arch in self.archive_queue:
                    remaining_index = self.archive_queue.index(last_arch)
                    self.archive_queue = self.archive_queue[remaining_index:]
                pause_msg = _build_pause_status_text(last_arch, out_p)
                self.prog_header_lbl.setText("Extraction paused")
                self.outcome_title.setText("Resume when you are ready")
                self.outcome_body.setText(pause_msg)
                self.resume_btn.setVisible(True)
                self.footer_status.setText("Extraction paused")
            else:
                self.last_failed_archive = last_arch if last_arch in self.run_destinations else ""
                raw_err = details[-1] if details else "Extraction failed."
                friendly = _friendly_error_message(raw_err)
                self.prog_header_lbl.setText("Extraction stopped")
                self.outcome_title.setText("Review the problem below")
                self.outcome_body.setText(friendly)
                self.view_log_err_btn.setVisible(True)
                self.back_btn.setVisible(True)
                self.footer_status.setText("Extraction stopped")

        def _open_last_output(self) -> None:
            target = self.last_output_dir or self.dest_edit.text().strip()
            if target and Path(target).exists():
                _open_folder(target)

        # --- Explorer IPC Polling ---
        def _pop_explorer_item(self) -> tuple[str, list[str], float | None]:
            action, paths = self.explorer_queue.get_nowait()
            req_ts: float | None = None
            meta_lock = getattr(self.explorer_queue, "_meta_lock", None)
            meta_times = getattr(self.explorer_queue, "_request_times", None)
            if meta_lock is not None and meta_times is not None:
                mkey = (action, tuple(paths))
                with meta_lock:
                    dq = meta_times.get(mkey)
                    if dq:
                        req_ts = dq.popleft()
                        if not dq:
                            meta_times.pop(mkey, None)
            return action, paths, req_ts

        def _should_enqueue(self, key: tuple[str, str, str], req_ts: float | None) -> bool:
            if any(_explorer_set_key(a, p) == key for a, p in self._pending_explorer):
                return False
            if key == self.active_explorer_req and (self.is_extracting or self.dialog_open):
                return False

            action = key[0]
            if action in ("folder", "here", "test"):
                prev = self.last_completed_req.get(key)
                if prev is not None:
                    prev_code, finished_ts = prev
                    if req_ts is not None:
                        if req_ts <= finished_ts:
                            return False
                    elif prev_code == 0 and (time.time() - finished_ts) < 1.5:
                        return False
                return True

            if action == "dialog":
                if self.dialog_open:
                    return False
                prev_ts = self.last_opened_req.get(key)
                if prev_ts is not None and req_ts is not None and req_ts <= prev_ts:
                    return False
                return True

            prev_ts = self.last_opened_req.get(key)
            if prev_ts is not None:
                check_ts = req_ts if req_ts is not None else time.time()
                if (check_ts - prev_ts) < 1.5:
                    return False
            return True

        def _poll_explorer(self) -> None:
            if self.explorer_queue is None:
                return
            batch: list[tuple[str, list[str], float | None]] = []
            while not self.explorer_queue.empty():
                batch.append(self._pop_explorer_item())

            for action, paths, req_ts in batch:
                existing = [p for p in paths if Path(p).exists()]
                if not existing:
                    continue
                for path in deduplicate_archive_inputs(existing):
                    resolved = str(Path(path).resolve())
                    if not Path(resolved).exists():
                        continue
                    key = _explorer_set_key(action, resolved)
                    if self._should_enqueue(key, req_ts):
                        self._pending_explorer.append((action, resolved))

            if self._pending_explorer and not (self.is_extracting or self.is_checking_archive or self.dialog_open):
                action, path = self._pending_explorer.pop(0)
                key = _explorer_set_key(action, path)
                immediate_run = action in ("here", "folder", "test")
                self.load_archives([path], append=False, preview=not immediate_run)
                self.showNormal()
                self.raise_()
                self.activateWindow()
                self.chk_dry.setChecked(action == "test")
                if action == "open":
                    self.last_opened_req[key] = time.time()
                elif action == "dialog":
                    self.active_explorer_req = key
                    self.open_extract_to_dialog()
                    if not self.dialog_open and not self.is_extracting:
                        self.active_explorer_req = None
                elif action == "here":
                    self.active_explorer_req = key
                    self.extract_here()
                    if not self.is_extracting:
                        self.active_explorer_req = None
                        self._inspect_in_background(path)
                elif action in ("folder", "test"):
                    self.active_explorer_req = key
                    self.start_extraction()
                    if not self.is_extracting:
                        self.active_explorer_req = None
                        self._inspect_in_background(path)


def launch_gui(
    initial_archive: str | None = None,
    open_extract_dialog: bool = False,
    explorer_queue=None,
    initial_keep_archive: bool = False,
) -> int:
    """Launches the ZeroExtract PySide6 Desktop Graphical User Interface."""
    if not HAS_PYSIDE6:
        print(
            "[ERROR] ZeroExtract GUI requires PySide6. Install it with: pip install zeroextract[gui]",
            file=sys.stderr,
        )
        return 1

    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv[:1])

    finder_handler = _FinderFileOpenHandler(app) if sys.platform == "darwin" else None
    win = ZeroExtractWindow(
        initial_archive=initial_archive,
        open_extract_dialog=open_extract_dialog,
        explorer_queue=explorer_queue,
        initial_keep_archive=initial_keep_archive,
    )
    if finder_handler is not None:
        finder_handler.window = win
    win.show()
    if owns_app:
        return int(app.exec())
    return 0


__all__ = ["launch_gui", "run_gui_preflight"]
