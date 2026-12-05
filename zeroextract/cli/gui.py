"""Modern PySide6 Desktop Graphical User Interface for ZeroExtract."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from typing import Any
import zipfile

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Qt, QTimer, Signal
    from PySide6.QtGui import QAction, QDragEnterEvent, QDragLeaveEvent, QDropEvent, QIcon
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
from zeroextract.formats.rar_sparse import RarSparseExtractor, is_rar_file
from zeroextract.formats.sevenz_sparse import SevenZSparseExtractor, is_7z_file
from zeroextract.fs.headroom import HeadroomMonitor
from zeroextract.safety.journal import TransactionJournal
from zeroextract.safety.preverify import PreflightReport, run_preflight


def run_gui_preflight(
    archive_path: str,
    *,
    output_dir: str | None = None,
    extract_here: bool = False,
    password: str | None = None,
    no_verify: bool = False,
    recover: bool = False,
    check_output_collisions: bool = True,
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
    )


@dataclass(slots=True)
class _ArchiveItem:
    """Normalized metadata for a single file or directory inside an archive."""

    name: str
    size: int
    packed_size: int
    is_dir: bool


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


def _build_pause_status_text(archive_path_str: str) -> str:
    """Builds the GUI status message shown when extraction is paused/cancelled."""
    sidecar_name = TransactionJournal.sidecar_path_for(archive_path_str).name if archive_path_str else "resume file"
    return (
        f"Paused safely. Archive was modified in-place; "
        f"do not delete {sidecar_name} next to your archive if you want to continue later."
    )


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
    """Reads archive member listings without modifying or extracting files.

    Returns:
        Tuple of (normalized entries, discovered volume paths).
    """
    arch_path = Path(archive_path_str)
    store_sc = (
        arch_path if arch_path.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(arch_path)
    ).resolve()
    if store_sc.exists():
        state = rar_store.load_manifest(store_sc)
        vols = [str((store_sc.parent / name).resolve()) for name, _ in state.get("volumes", [])]
        items = [
            _ArchiveItem(
                name=m["name"].replace("\\", "/"),
                size=int(m.get("size", 0)),
                packed_size=int(m.get("size", 0)),
                is_dir=bool(m.get("dir", False)),
            )
            for m in state.get("members", [])
        ]
        return items, vols or [str(arch_path)]

    zip_sc = (
        arch_path if arch_path.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(arch_path)
    ).resolve()
    if zip_sc.exists():
        state = rar_store.load_manifest(zip_sc)
        vols = [str((zip_sc.parent / entry[0]).resolve()) for entry in state.get("volumes", [])]
        items = [
            _ArchiveItem(
                name=m["filename"].replace("\\", "/"),
                size=int(m.get("uncompressed_size", 0)),
                packed_size=int(m.get("compressed_size", 0)),
                is_dir=bool(m.get("is_dir", False)),
            )
            for m in state.get("members", [])
        ]
        return items, vols or [str(arch_path)]

    streamer = MultiVolumeStreamer(first_volume_path=str(arch_path))
    try:
        volumes = streamer.discover_volumes(str(arch_path))
    except Exception:
        volumes = [str(arch_path)]

    items: list[_ArchiveItem] = []
    first_path = Path(volumes[0]) if len(volumes) > 1 else arch_path

    if is_rar_file(first_path):
        entries = RarSparseExtractor(
            first_path,
            volumes=volumes if len(volumes) > 1 else None,
        ).get_entries(password=password)
        for e in entries:
            items.append(
                _ArchiveItem(
                    name=e.name.replace("\\", "/"),
                    size=e.unpacked_size,
                    packed_size=e.packed_size,
                    is_dir=e.is_dir,
                )
            )
        return items, volumes

    if is_7z_file(first_path):
        entries_7z = SevenZSparseExtractor(first_path).get_entries(password=password)
        for e in entries_7z:
            items.append(
                _ArchiveItem(
                    name=e.name.replace("\\", "/"),
                    size=e.size,
                    packed_size=e.packed_size,
                    is_dir=e.is_dir,
                )
            )
        return items, volumes

    if len(volumes) > 1:
        reader = streamer.open_stream(str(arch_path))
        try:
            with zipfile.ZipFile(reader, "r") as zf:
                for info in zf.infolist():
                    items.append(
                        _ArchiveItem(
                            name=info.filename.replace("\\", "/"),
                            size=info.file_size,
                            packed_size=info.compress_size,
                            is_dir=info.is_dir(),
                        )
                    )
        finally:
            reader.close()
        return items, volumes

    with zipfile.ZipFile(arch_path, "r") as zf:
        for info in zf.infolist():
            items.append(
                _ArchiveItem(
                    name=info.filename.replace("\\", "/"),
                    size=info.file_size,
                    packed_size=info.compress_size,
                    is_dir=info.is_dir(),
                )
            )
    return items, volumes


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
    "surface": "#111827",
    "card": "#1e293b",
    "card_alt": "#162032",
    "border": "#334155",
    "text": "#f8fafc",
    "muted": "#94a3b8",
    "accent": "#0ea5e9",
    "accent_hover": "#38bdf8",
    "accent_text": "#ffffff",
    "success": "#22c55e",
    "success_bg": "#052e16",
    "warning": "#f59e0b",
    "warning_bg": "#2a1d06",
    "warning_border": "#92400e",
    "danger": "#ef4444",
    "danger_bg": "#2b0d12",
    "danger_border": "#991b1b",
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
    "accent": "#0284c7",
    "accent_hover": "#0369a1",
    "accent_text": "#ffffff",
    "success": "#16a34a",
    "success_bg": "#dcfce7",
    "warning": "#b45309",
    "warning_bg": "#fef3c7",
    "warning_border": "#f59e0b",
    "danger": "#dc2626",
    "danger_bg": "#fee2e2",
    "danger_border": "#ef4444",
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
        QFrame#TopBar, QFrame#FooterBar {{
            background-color: {t['surface']};
            border-bottom: 1px solid {t['border']};
        }}
        QFrame#FooterBar {{
            border-bottom: none;
            border-top: 1px solid {t['border']};
        }}
        QFrame#Card, QFrame#MetricCard, QFrame#OutcomeCard {{
            background-color: {t['card']};
            border: 1px solid {t['border']};
            border-radius: 12px;
        }}
        QFrame#DropZone {{
            background-color: {t['drop_bg']};
            border: 2px dashed {t['border']};
            border-radius: 18px;
        }}
        QFrame#DropZone[dragActive="true"] {{
            background-color: {t['drop_active']};
            border: 2px dashed {t['accent']};
        }}
        QFrame#WarningBanner {{
            background-color: {t['warning_bg']};
            border: 1px solid {t['warning_border']};
            border-radius: 10px;
        }}
        QFrame#ErrorBanner {{
            background-color: {t['danger_bg']};
            border: 1px solid {t['danger_border']};
            border-radius: 10px;
        }}
        QFrame#SuccessBanner {{
            background-color: {t['success_bg']};
            border: 1px solid {t['success']};
            border-radius: 10px;
        }}
        QLabel#AppTitle {{
            font-size: 16px;
            font-weight: 700;
            color: {t['text']};
        }}
        QLabel#HeroTitle {{
            font-size: 22px;
            font-weight: 700;
            color: {t['text']};
        }}
        QLabel#HeroSubtitle {{
            font-size: 13px;
            color: {t['muted']};
        }}
        QLabel#SectionTitle {{
            font-size: 15px;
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
            text-transform: uppercase;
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
        QLabel#MetricValueSuccess {{
            color: {t['success']};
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
            opacity: 0.5;
            color: {t['muted']};
        }}
        QPushButton#PrimaryBtn {{
            background-color: {t['accent']};
            border: none;
            color: {t['accent_text']};
            padding: 10px 18px;
            font-size: 13px;
            font-weight: 700;
        }}
        QPushButton#PrimaryBtn:hover {{
            background-color: {t['accent_hover']};
        }}
        QPushButton#DangerBtn {{
            background-color: {t['danger']};
            border: none;
            color: #ffffff;
            padding: 9px 16px;
            font-weight: 700;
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
    ]
    for p in candidates:
        if p is not None and p.exists():
            return p
    return None


if HAS_PYSIDE6:

    class _WorkerSignals(QtCore.QObject):
        inspect_done = Signal(list, list, str)
        inspect_err = Signal(str, str)
        log_msg = Signal(str, str)
        status_msg = Signal(str)
        progress = Signal(float, str, str, str)
        space_saved = Signal(int)
        extract_done = Signal(int, str, str, bool, list)
        test_done = Signal(bool, str, str, list, list)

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
            "All Supported Archives (*.zip *.zip64 *.z01 *.rar *.r00 *.7z *.001);;"
            "ZIP Archives (*.zip *.zip64 *.z01 *.zip.001);;"
            "RAR Archives (*.rar *.r00);;"
            "7-Zip Archives (*.7z *.001);;"
            "All Files (*)"
        )

        def __init__(
            self,
            initial_archive: str | None = None,
            open_extract_dialog: bool = False,
            explorer_queue: Any = None,
        ) -> None:
            super().__init__()
            self.setWindowTitle(f"ZeroExtract v{__version__}")
            self.resize(960, 680)
            self.setMinimumSize(760, 540)
            self.setAcceptDrops(True)

            icon_p = _resolve_icon_path()
            if icon_p is not None:
                self.setWindowIcon(QIcon(str(icon_p)))

            # State
            self.dark_mode = True
            self.archive_queue: list[str] = []
            self.current_archive = ""
            self.password_value = ""
            self.current_items: list[_ArchiveItem] = []
            self.current_folder = ""
            self.row_kind_map: list[tuple[str, str]] = []
            self.is_extracting = False
            self.dialog_open = False
            self.cancel_event = threading.Event()
            self.peak_saved_bytes = 0
            self.saved_lock = threading.Lock()
            self.last_output_dir = ""

            # Explorer IPC state
            self.explorer_queue = explorer_queue
            self.active_explorer_req: tuple[str, str, str] | None = None
            self.last_completed_req: dict[tuple[str, str, str], tuple[int, float]] = {}
            self.last_opened_req: dict[tuple[str, str, str], float] = {}
            self._pending_explorer: list[tuple[str, str]] = []

            self.signals = _WorkerSignals()
            self._connect_signals()
            self._build_ui()
            self._apply_theme()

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
            self.signals.extract_done.connect(self._on_extract_done)
            self.signals.test_done.connect(self._on_test_done)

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
            top_lay.setContentsMargins(18, 10, 18, 10)

            title_lbl = QLabel("ZeroExtract")
            title_lbl.setObjectName("AppTitle")
            ver_badge = QLabel(f"v{__version__}")
            ver_badge.setObjectName("PillBadge")
            top_lay.addWidget(title_lbl)
            top_lay.addWidget(ver_badge)
            top_lay.addStretch(1)

            self.top_free_badge = QLabel("Free Space: --")
            self.top_free_badge.setObjectName("PillBadge")
            top_lay.addWidget(self.top_free_badge)

            self.theme_btn = QPushButton("Light Mode")
            self.theme_btn.setObjectName("GhostBtn")
            self.theme_btn.clicked.connect(self._toggle_theme)
            top_lay.addWidget(self.theme_btn)
            root_layout.addWidget(top_bar)

            # Main stacked pages: 0=Hero, 1=Workspace, 2=Progress/Outcome
            self.stack = QStackedWidget()
            self.stack.addWidget(self._build_hero_page())
            self.stack.addWidget(self._build_workspace_page())
            self.stack.addWidget(self._build_progress_page())
            root_layout.addWidget(self.stack, 1)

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
            self.footer_status = QLabel("Drop an archive (.zip, .rar, .7z) anywhere to start.")
            self.footer_status.setObjectName("MutedLabel")
            foot_lay.addWidget(self.footer_status, 1)

            self.log_toggle_btn = QPushButton("Details / Log")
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

        def _build_hero_page(self) -> QWidget:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(36, 32, 36, 32)
            lay.addStretch(1)

            self.drop_zone = QFrame()
            self.drop_zone.setObjectName("DropZone")
            self.drop_zone.setMinimumHeight(340)
            dz_lay = QVBoxLayout(self.drop_zone)
            dz_lay.setAlignment(Qt.AlignCenter)
            dz_lay.setSpacing(12)
            dz_lay.setContentsMargins(32, 32, 32, 32)

            icon_badge = QLabel("ZIP  •  RAR  •  7Z")
            icon_badge.setObjectName("VolumeBadge")
            icon_badge.setAlignment(Qt.AlignCenter)
            dz_lay.addWidget(icon_badge, 0, Qt.AlignCenter)

            hero_title = QLabel("Drop your .zip, .rar, or .7z here")
            hero_title.setObjectName("HeroTitle")
            hero_title.setAlignment(Qt.AlignCenter)
            dz_lay.addWidget(hero_title)

            hero_sub = QLabel(
                "Extract huge games and archives without needing 2x free disk space.\n"
                "Drag & drop a file or multi-part archive onto this window, or choose one below."
            )
            hero_sub.setObjectName("HeroSubtitle")
            hero_sub.setAlignment(Qt.AlignCenter)
            dz_lay.addWidget(hero_sub)

            btn_row = QHBoxLayout()
            btn_row.setSpacing(10)
            choose_btn = QPushButton("Choose Archive")
            choose_btn.setObjectName("PrimaryBtn")
            choose_btn.setMinimumWidth(170)
            choose_btn.clicked.connect(lambda: self.browse_open(False))
            btn_row.addWidget(choose_btn)
            dz_lay.addLayout(btn_row)

            hint = QLabel("Supports multi-part archives (.part01.rar, .z01, .7z.001) • In-place space recovery")
            hint.setObjectName("MutedLabel")
            hint.setAlignment(Qt.AlignCenter)
            dz_lay.addWidget(hint)

            lay.addWidget(self.drop_zone)
            lay.addStretch(1)
            return page

        def _build_workspace_page(self) -> QWidget:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(18, 14, 18, 10)
            lay.setSpacing(10)

            # Archive Header Card
            hdr_card = QFrame()
            hdr_card.setObjectName("Card")
            hdr_lay = QVBoxLayout(hdr_card)
            hdr_lay.setContentsMargins(14, 12, 14, 12)
            hdr_lay.setSpacing(8)

            top_row = QHBoxLayout()
            self.arch_name_lbl = QLabel("archive.zip")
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

            add_btn = QPushButton("Add More")
            add_btn.setObjectName("GhostBtn")
            add_btn.clicked.connect(lambda: self.browse_open(True))
            top_row.addWidget(add_btn)

            clear_btn = QPushButton("Change File")
            clear_btn.setObjectName("GhostBtn")
            clear_btn.clicked.connect(self.clear_loaded)
            top_row.addWidget(clear_btn)
            hdr_lay.addLayout(top_row)

            self.summary_lbl = QLabel("Inspecting archive...")
            self.summary_lbl.setObjectName("MutedLabel")
            hdr_lay.addWidget(self.summary_lbl)

            # Destination row
            dest_row = QHBoxLayout()
            dest_row.addWidget(QLabel("Extract to:"))
            self.dest_edit = QLineEdit()
            self.dest_edit.textChanged.connect(self.update_free_space)
            dest_row.addWidget(self.dest_edit, 1)

            browse_dest_btn = QPushButton("Browse...")
            browse_dest_btn.clicked.connect(self._browse_dest)
            dest_row.addWidget(browse_dest_btn)

            extract_here_btn = QPushButton("Extract Here")
            extract_here_btn.clicked.connect(self.extract_here)
            dest_row.addWidget(extract_here_btn)
            hdr_lay.addLayout(dest_row)

            # Unmistakable In-Place Warning Banner
            warn_banner = QFrame()
            warn_banner.setObjectName("WarningBanner")
            w_lay = QHBoxLayout(warn_banner)
            w_lay.setContentsMargins(10, 7, 10, 7)
            warn_lbl = QLabel(
                "In-place extraction: ZeroExtract frees space as files extract — original archive parts "
                "will shrink or be removed when finished. Keep a backup if you still need the archive."
            )
            warn_lbl.setWordWrap(True)
            w_lay.addWidget(warn_lbl)
            hdr_lay.addWidget(warn_banner)

            # Primary actions + Advanced toggle
            act_row = QHBoxLayout()
            self.extract_btn = QPushButton("Extract Now")
            self.extract_btn.setObjectName("PrimaryBtn")
            self.extract_btn.clicked.connect(lambda: self.start_extraction())
            act_row.addWidget(self.extract_btn)

            self.test_btn = QPushButton("Check Archive")
            self.test_btn.clicked.connect(self.test_archive)
            act_row.addWidget(self.test_btn)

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
            adv_lay = QHBoxLayout(self.adv_drawer)
            adv_lay.setContentsMargins(4, 6, 4, 2)
            adv_lay.setSpacing(18)

            self.chk_verify = QCheckBox("Verify files before extracting (Recommended)")
            self.chk_verify.setChecked(True)
            self.chk_verify.setToolTip("Checks archive integrity before modifying any files.")

            self.chk_dry = QCheckBox("Test without changing files")
            self.chk_dry.setChecked(False)
            self.chk_dry.setToolTip("Simulates extraction without writing or deleting anything.")

            self.chk_recover = QCheckBox("Fix damaged ZIP")
            self.chk_recover.setChecked(False)
            self.chk_recover.setToolTip("Scans local headers if a ZIP file's central directory is missing.")

            adv_lay.addWidget(self.chk_verify)
            adv_lay.addWidget(self.chk_dry)
            adv_lay.addWidget(self.chk_recover)
            adv_lay.addStretch(1)
            hdr_lay.addWidget(self.adv_drawer)

            lay.addWidget(hdr_card)

            # Archive Contents Browser
            browser_bar = QHBoxLayout()
            self.inside_lbl = QLabel("Inside: /")
            self.inside_lbl.setObjectName("MutedLabel")
            browser_bar.addWidget(self.inside_lbl)
            browser_bar.addStretch(1)
            self.search_edit = QLineEdit()
            self.search_edit.setPlaceholderText("Filter files inside archive...")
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
            self.tree.itemDoubleClicked.connect(self._on_tree_double_click)
            lay.addWidget(self.tree, 1)

            return page

        def _build_progress_page(self) -> QWidget:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(28, 24, 28, 24)
            lay.setSpacing(16)

            self.prog_header_lbl = QLabel("Extracting...")
            self.prog_header_lbl.setObjectName("HeroTitle")
            lay.addWidget(self.prog_header_lbl)

            self.prog_vol_badge = QLabel("")
            self.prog_vol_badge.setObjectName("VolumeBadge")
            self.prog_vol_badge.setVisible(False)
            lay.addWidget(self.prog_vol_badge, 0, Qt.AlignLeft)

            # Gamer-Friendly Live Metric Cards
            metrics_row = QHBoxLayout()
            metrics_row.setSpacing(12)
            self.m_progress = self._make_metric_card("Progress", "0.0%", "MetricValueAccent")
            self.m_free = self._make_metric_card("Free Space", "--", "MetricValue")
            self.m_saved = self._make_metric_card("Space Saved", "0 B", "MetricValueSuccess")
            self.m_speed = self._make_metric_card("Speed", "0.00 B/s", "MetricValue")
            self.m_eta = self._make_metric_card("ETA", "--:--", "MetricValue")
            for card, _lbl in (self.m_progress, self.m_free, self.m_saved, self.m_speed, self.m_eta):
                metrics_row.addWidget(card, 1)
            lay.addLayout(metrics_row)

            # Progress Bar + Current File
            prog_card = QFrame()
            prog_card.setObjectName("Card")
            pc_lay = QVBoxLayout(prog_card)
            pc_lay.setContentsMargins(16, 14, 16, 14)
            pc_lay.setSpacing(8)
            self.progress_bar = QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            pc_lay.addWidget(self.progress_bar)

            self.current_file_lbl = QLabel("Preparing...")
            self.current_file_lbl.setObjectName("MutedLabel")
            pc_lay.addWidget(self.current_file_lbl)
            lay.addWidget(prog_card)

            # Action / Outcome Cards
            self.pause_btn = QPushButton("Pause Safely")
            self.pause_btn.setObjectName("DangerBtn")
            self.pause_btn.clicked.connect(self.on_cancel_clicked)
            lay.addWidget(self.pause_btn, 0, Qt.AlignLeft)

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
            oc_lay.addWidget(self.outcome_body)

            oc_btns = QHBoxLayout()
            self.open_folder_btn = QPushButton("Open Output Folder")
            self.open_folder_btn.setObjectName("PrimaryBtn")
            self.open_folder_btn.clicked.connect(self._open_last_output)
            oc_btns.addWidget(self.open_folder_btn)

            self.resume_btn = QPushButton("Resume Extraction")
            self.resume_btn.setObjectName("PrimaryBtn")
            self.resume_btn.clicked.connect(lambda: self.start_extraction())
            oc_btns.addWidget(self.resume_btn)

            self.view_log_err_btn = QPushButton("View Details / Log")
            self.view_log_err_btn.clicked.connect(self._show_log_drawer)
            oc_btns.addWidget(self.view_log_err_btn)

            self.back_btn = QPushButton("Back to Archive")
            self.back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(1))
            oc_btns.addWidget(self.back_btn)

            self.another_btn = QPushButton("Extract Another")
            self.another_btn.clicked.connect(self.clear_loaded)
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
        def _apply_theme(self) -> None:
            self.setStyleSheet(_build_stylesheet(self.dark_mode))
            self.theme_btn.setText("Light Mode" if self.dark_mode else "Dark Mode")

        def _toggle_theme(self) -> None:
            self.dark_mode = not self.dark_mode
            self._apply_theme()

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
        def dragEnterEvent(self, event: QDragEnterEvent) -> None:
            if not self.is_extracting and event.mimeData().hasUrls():
                event.acceptProposedAction()
                self.drop_zone.setProperty("dragActive", True)
                self.drop_zone.style().unpolish(self.drop_zone)
                self.drop_zone.style().polish(self.drop_zone)

        def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
            self.drop_zone.setProperty("dragActive", False)
            self.drop_zone.style().unpolish(self.drop_zone)
            self.drop_zone.style().polish(self.drop_zone)

        def dropEvent(self, event: QDropEvent) -> None:
            self.drop_zone.setProperty("dragActive", False)
            self.drop_zone.style().unpolish(self.drop_zone)
            self.drop_zone.style().polish(self.drop_zone)
            if self.is_extracting:
                return
            urls = event.mimeData().urls()
            paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
            if paths:
                self.load_archives(paths, append=False)

        # --- Archive Loading & Inspection ---
        def _norm_path(self, raw: str) -> str:
            if sys.platform == "win32":
                return normalize_windows_path(raw)
            return raw.strip().strip('"').strip("'")

        def update_free_space(self) -> None:
            target = self.dest_edit.text().strip() or self.current_archive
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
            self.arch_name_lbl.setText(Path(primary).name)

            if len(self.archive_queue) > 1:
                self.queue_badge.setText(f"{len(self.archive_queue)} archives queued")
                self.queue_badge.setVisible(True)
            else:
                self.queue_badge.setVisible(False)

            if not self.dest_edit.text().strip() or not append:
                default_out = str(default_output_dir(primary))
                try:
                    p_prim = Path(primary)
                    sj = (p_prim if p_prim.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(p_prim)).resolve()
                    zj = (p_prim if p_prim.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(p_prim)).resolve()
                    if sj.exists():
                        default_out = str(rar_store.load_manifest(sj)["root"])
                    elif zj.exists():
                        default_out = str(rar_store.load_manifest(zj)["root"])
                except Exception:
                    pass
                self.dest_edit.setText(default_out)

            self.stack.setCurrentIndex(1)
            self.update_free_space()
            if preview:
                self._inspect_in_background(primary)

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
            self.current_items = items
            self.current_folder = ""
            self.search_edit.setText("")
            total_sz = sum(i.size for i in items if not i.is_dir)
            total_pk = sum(i.packed_size for i in items if not i.is_dir)
            file_cnt = sum(1 for i in items if not i.is_dir)

            if len(volumes) > 1:
                badge = f"{len(volumes)}-part archive — old parts will auto-clean as they finish"
                self.volume_badge.setText(badge)
                self.volume_badge.setVisible(True)
                self.prog_vol_badge.setText(badge)
                self.prog_vol_badge.setVisible(True)
            else:
                self.volume_badge.setVisible(False)
                self.prog_vol_badge.setVisible(False)

            self.summary_lbl.setText(
                f"{file_cnt} files  •  {_format_bytes_human(total_sz)} unpacked  •  {_format_bytes_human(total_pk)} packed"
            )
            self.footer_status.setText(f"Ready — {Path(arch_path_str).name}")
            self._refresh_tree()

        def _on_inspect_err(self, err: str, arch_path_str: str) -> None:
            self.current_items = []
            self.current_folder = ""
            self.volume_badge.setVisible(False)
            self.summary_lbl.setText("Preview unavailable — you can still extract or enable 'Fix damaged ZIP' in Advanced.")
            self.footer_status.setText(f"Ready — {Path(arch_path_str).name}")
            self._append_log("INFO", f"Preview skipped for {Path(arch_path_str).name}: {err}")
            self._refresh_tree()

        def _refresh_tree(self) -> None:
            self.tree.clear()
            self.row_kind_map.clear()
            rows = _build_folder_view(self.current_items, self.current_folder, self.search_edit.text())
            for kind, disp_name, sz_str, pk_str, type_str, _is_dir in rows:
                prefix = "⬆ " if kind == "up" else ("📁 " if kind == "dir" else "📄 ")
                item = QTreeWidgetItem([f"{prefix}{disp_name}", sz_str, pk_str, type_str])
                self.tree.addTopLevelItem(item)
                self.row_kind_map.append((kind, disp_name))
            loc = f"/{self.current_folder}" if self.current_folder else "/"
            self.inside_lbl.setText(f"Inside: {loc}")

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
            self.footer_status.setText("Drop an archive (.zip, .rar, .7z) anywhere to start.")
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

        def test_archive(self) -> None:
            if self.is_extracting or not self.current_archive:
                return
            arch_p = self.current_archive
            out_p = self.dest_edit.text().strip() or None
            pwd_val = self.password_value or None
            use_recover = self.chk_recover.isChecked()
            self.footer_status.setText(f"Checking '{Path(arch_p).name}'...")

            def _worker() -> None:
                report = run_gui_preflight(
                    arch_p,
                    output_dir=out_p,
                    password=pwd_val,
                    no_verify=False,
                    recover=use_recover,
                    check_output_collisions=False,
                )
                self.signals.test_done.emit(
                    report.ok,
                    arch_p,
                    report.format_summary(),
                    list(report.warnings),
                    list(report.errors),
                )

            threading.Thread(target=_worker, daemon=True).start()

        def _on_test_done(self, ok: bool, arch_p: str, summary: str, warnings: list, errors: list) -> None:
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

        def start_extraction(self, dest_override: str | None = None, extract_here: bool = False) -> None:
            if self.is_extracting:
                return
            targets = list(self.archive_queue) if self.archive_queue else ([self.current_archive] if self.current_archive else [])
            targets = [t for t in targets if t]
            if not targets:
                return

            for t in targets:
                if not Path(t).exists():
                    QMessageBox.critical(self, "File Not Found", f"Archive file does not exist:\n{t}")
                    return

            if extract_here:
                self.dest_edit.setText(str(Path(targets[0]).resolve().parent))
            elif dest_override is not None:
                self.dest_edit.setText(dest_override)
            elif not self.dest_edit.text().strip():
                self.dest_edit.setText(str(default_output_dir(targets[0])))
            self.update_free_space()

            if not self.password_value and self.chk_verify.isChecked():
                probe = run_gui_preflight(
                    targets[0],
                    output_dir=None if extract_here else (self.dest_edit.text().strip() or None),
                    extract_here=extract_here,
                    no_verify=True,
                    recover=self.chk_recover.isChecked(),
                    check_output_collisions=False,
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
            self.peak_saved_bytes = 0
            self.is_extracting = True
            self.last_output_dir = self.dest_edit.text().strip()

            # Switch to live extraction view
            self.prog_header_lbl.setText(
                f"Testing {Path(targets[0]).name}..." if self.chk_dry.isChecked() else f"Extracting {Path(targets[0]).name}"
            )
            self.m_progress[1].setText("0.0%")
            self.m_saved[1].setText("0 B")
            self.m_speed[1].setText("0.00 B/s")
            self.m_eta[1].setText("--:--")
            self.progress_bar.setValue(0)
            self.current_file_lbl.setText("Checking archive and preparing space...")
            self.pause_btn.setVisible(True)
            self.pause_btn.setEnabled(True)
            self.outcome_card.setVisible(False)
            self.stack.setCurrentIndex(2)

            threading.Thread(
                target=self._extraction_worker,
                args=(targets, extract_here),
                daemon=True,
            ).start()

        def _extraction_worker(self, targets: list[str], use_extract_here: bool) -> None:
            from zeroextract.cli.main import extract_single_archive

            out_p = self.dest_edit.text().strip()
            pwd_val = self.password_value or None
            is_dry = self.chk_dry.isChecked()
            no_ver = not self.chk_verify.isChecked()
            use_recover = self.chk_recover.isChecked()
            signals = self.signals
            saved_lock = self.saved_lock
            dry_summaries: list[str] = []
            error_messages: list[str] = []

            def record_space_saved(delta: int) -> None:
                if delta <= 0:
                    return
                with saved_lock:
                    self.peak_saved_bytes += delta
                    total_saved = self.peak_saved_bytes
                signals.space_saved.emit(total_saved)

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
                    spd_str = self.format_throughput(speed)
                    eta_str = self.format_eta(eta)
                    member_note = f"Extracting: {Path(current_member).name}" if current_member else ""
                    signals.progress.emit(pct, spd_str, eta_str, member_note)

            gui_ui = GuiUI(quiet=False)
            final_code = 0
            last_arch = targets[-1]

            try:
                for idx, arch_p in enumerate(targets):
                    if self.cancel_event.is_set():
                        final_code = 130
                        break
                    last_arch = arch_p
                    if len(targets) > 1:
                        signals.log_msg.emit("INFO", f"Processing archive {idx + 1}/{len(targets)}: {Path(arch_p).name}")
                    code = extract_single_archive(
                        archive_path_str=arch_p,
                        output_dir_str=None if use_extract_here else (out_p or None),
                        dry_run=is_dry,
                        no_verify=no_ver,
                        chunk_size=1048576,
                        min_headroom=10 * 1024 * 1024,
                        ui=gui_ui,
                        password=pwd_val,
                        cancel_event=self.cancel_event,
                        on_space_saved=record_space_saved,
                        recover=use_recover,
                        extract_here=use_extract_here,
                    )
                    if code != 0:
                        final_code = code
                        break
            except Exception as exc:
                final_code = 1
                error_messages.append(str(exc))
                signals.log_msg.emit("ERROR", str(exc))

            detail_list = dry_summaries if is_dry else error_messages
            signals.extract_done.emit(final_code, last_arch, out_p, is_dry, detail_list)

        def on_cancel_clicked(self) -> None:
            if not self.is_extracting:
                return
            self.cancel_event.set()
            self.pause_btn.setEnabled(False)
            self.footer_status.setText("Pausing safely (saving resume state)...")

        # --- Signal Slots ---
        def _append_log(self, level: str, message: str) -> None:
            self.log_view.appendPlainText(f"[{level}] {message}")

        def _on_status_msg(self, msg: str) -> None:
            self.footer_status.setText(msg)

        def _on_progress(self, pct: float, spd_str: str, eta_str: str, member_note: str) -> None:
            val = max(0, min(100, int(round(pct))))
            self.progress_bar.setValue(val)
            self.m_progress[1].setText(f"{pct:.1f}%")
            self.m_speed[1].setText(spd_str)
            self.m_eta[1].setText(eta_str)
            if member_note:
                self.current_file_lbl.setText(member_note)

        def _on_space_saved(self, total_saved: int) -> None:
            self.m_saved[1].setText(_format_bytes_human(total_saved))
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
            self.pause_btn.setVisible(False)
            self.update_free_space()

            self.outcome_card.setVisible(True)
            self.open_folder_btn.setVisible(False)
            self.resume_btn.setVisible(False)
            self.view_log_err_btn.setVisible(False)
            self.back_btn.setVisible(False)
            self.another_btn.setVisible(True)

            if final_code == 0:
                self.progress_bar.setValue(100)
                self.m_progress[1].setText("100.0%")
                self.m_eta[1].setText("00:00")
                if is_dry:
                    self.prog_header_lbl.setText("Test Complete — No Files Changed")
                    self.outcome_title.setText("Simulation Passed")
                    summary = "\n".join(details) if details else "Archive verified. Zero files written or modified."
                    self.outcome_body.setText(summary)
                    self.back_btn.setVisible(True)
                    self.footer_status.setText("Dry-run test passed.")
                else:
                    saved_str = _format_bytes_human(self.peak_saved_bytes)
                    self.prog_header_lbl.setText("Extraction Complete!")
                    self.outcome_title.setText("All Files Extracted")
                    self.outcome_body.setText(
                        f"Saved {saved_str} of extra disk space while extracting.\n"
                        f"Output folder: {out_p}"
                    )
                    self.open_folder_btn.setVisible(True)
                    self.footer_status.setText(f"Extraction complete -> {out_p}")
            elif final_code == 130:
                pause_msg = _build_pause_status_text(last_arch)
                self.prog_header_lbl.setText("Extraction Paused Safely")
                self.outcome_title.setText("Paused — Keep Your Resume File")
                self.outcome_body.setText(pause_msg)
                self.resume_btn.setVisible(True)
                self.footer_status.setText(pause_msg)
            else:
                raw_err = details[-1] if details else "Extraction failed."
                friendly = _friendly_error_message(raw_err)
                self.prog_header_lbl.setText("Extraction Stopped")
                self.outcome_title.setText("Could Not Finish Extraction")
                self.outcome_body.setText(friendly)
                self.view_log_err_btn.setVisible(True)
                self.back_btn.setVisible(True)
                self.footer_status.setText("Extraction halted with errors.")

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

            if self._pending_explorer and not self.is_extracting and not self.dialog_open:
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
                elif action in ("folder", "test"):
                    self.active_explorer_req = key
                    self.start_extraction()
                    if not self.is_extracting:
                        self.active_explorer_req = None


def launch_gui(
    initial_archive: str | None = None,
    open_extract_dialog: bool = False,
    explorer_queue=None,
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

    win = ZeroExtractWindow(
        initial_archive=initial_archive,
        open_extract_dialog=open_extract_dialog,
        explorer_queue=explorer_queue,
    )
    win.show()
    if owns_app:
        return int(app.exec())
    return 0


__all__ = ["launch_gui", "run_gui_preflight"]
