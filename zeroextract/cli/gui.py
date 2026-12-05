"""Desktop Graphical User Interface for ZeroExtract (WinRAR-style archive manager)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import queue
import sys
import threading
from typing import Optional
import zipfile

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
    HAS_TKINTER = True
except ImportError:
    HAS_TKINTER = False

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD  # type: ignore
    HAS_TKDND = True
except ImportError:
    HAS_TKDND = False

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
    if lower.endswith(".rar") or ".part" in lower and lower.endswith(".rar") or lower.endswith((".r00", ".r01")) or (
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
    sidecar_name = TransactionJournal.sidecar_path_for(archive_path_str).name if archive_path_str else "sidecar journal"
    return (
        f"Paused safely. Archive was modified in-place; "
        f"keep {sidecar_name} to resume."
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
    """Parses TkDND drop payload (handles braced paths with spaces)."""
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


def launch_gui(
    initial_archive: str | None = None,
    open_extract_dialog: bool = False,
    explorer_queue=None,
) -> int:
    """Launches the ZeroExtract WinRAR-style Desktop Graphical User Interface."""
    if not HAS_TKINTER:
        print("[ERROR] Tkinter is not available in this Python environment.", file=sys.stderr)
        return 1

    root = TkinterDnD.Tk() if HAS_TKDND else tk.Tk()
    root.title(f"ZeroExtract v{__version__} — Zero-Space Archive Manager")
    root.geometry("920x660")
    root.minsize(720, 520)

    meipass = getattr(sys, "_MEIPASS", None)
    icon_candidates = [
        Path(meipass) / "zeroextract.ico" if meipass else None,
        Path(__file__).resolve().parent.parent.parent / "zeroextract.ico",
        Path(sys.executable).resolve().parent / "zeroextract.ico",
    ]
    for icon_path in icon_candidates:
        if icon_path is not None and icon_path.exists():
            try:
                root.iconbitmap(str(icon_path))
                break
            except Exception:
                pass

    # Palette & ttk styling
    BG = "#f4f6f9"
    SURFACE = "#ffffff"
    BORDER = "#d8dee6"
    ACCENT = "#0067c0"
    ACCENT_HOVER = "#0056a3"
    TEXT = "#1f2328"
    MUTED = "#59636e"
    SUCCESS = "#1a7f37"
    FONT_FAMILY = "Segoe UI" if sys.platform == "win32" else "TkDefaultFont"

    root.configure(bg=BG)
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(".", font=(FONT_FAMILY, 9), background=BG, foreground=TEXT)
    style.configure("TFrame", background=BG)
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Surface.TLabel", background=SURFACE, foreground=TEXT, font=(FONT_FAMILY, 8))
    style.configure("SurfaceMuted.TLabel", background=SURFACE, foreground=MUTED, font=(FONT_FAMILY, 8))
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=(FONT_FAMILY, 8))
    style.configure("Metric.TLabel", background=SURFACE, foreground=ACCENT, font=(FONT_FAMILY, 8, "bold"))
    style.configure("Saved.TLabel", background=SURFACE, foreground=SUCCESS, font=(FONT_FAMILY, 8, "bold"))
    style.configure("Toolbar.TFrame", background=SURFACE)
    style.configure(
        "Tool.TButton",
        background=SURFACE,
        foreground=TEXT,
        borderwidth=1,
        relief="flat",
        padding=(10, 6),
        font=(FONT_FAMILY, 9),
    )
    style.map("Tool.TButton", background=[("active", "#e8eef5"), ("pressed", "#dce5f0")])
    style.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#ffffff",
        borderwidth=0,
        padding=(14, 6),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "Accent.TButton",
        background=[("active", ACCENT_HOVER), ("disabled", "#9eb8d0")],
        foreground=[("disabled", "#eef3f8")],
    )
    style.configure(
        "Treeview",
        background=SURFACE,
        fieldbackground=SURFACE,
        foreground=TEXT,
        rowheight=24,
        borderwidth=0,
        font=(FONT_FAMILY, 9),
    )
    style.configure(
        "Treeview.Heading",
        background="#eef1f5",
        foreground=TEXT,
        font=(FONT_FAMILY, 9, "bold"),
        padding=(6, 4),
    )
    style.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", TEXT)])
    style.configure("Horizontal.TProgressbar", troughcolor="#e2e8f0", background=ACCENT, thickness=12)

    def _norm_path(raw: str) -> str:
        if sys.platform == "win32":
            return normalize_windows_path(raw)
        return raw.strip().strip('"').strip("'")

    # Application state
    archive_queue: list[str] = []
    current_archive_var = tk.StringVar(value="")
    output_dir_var = tk.StringVar(value="")
    password_var = tk.StringVar(value="")
    preverify_var = tk.BooleanVar(value=True)
    dry_run_var = tk.BooleanVar(value=False)
    recover_var = tk.BooleanVar(value=False)
    search_var = tk.StringVar(value="")
    show_log_var = tk.BooleanVar(value=False)

    status_var = tk.StringVar(value="Open or drag-and-drop an archive (.zip, .z01, .rar, .7z) to begin.")
    summary_var = tk.StringVar(value="No archive loaded")
    free_space_var = tk.StringVar(value="Free: --")
    peak_saved_var = tk.StringVar(value="Space Saved: 0 B")
    speed_eta_var = tk.StringVar(value="")
    volume_badge_var = tk.StringVar(value="")

    current_items: list[_ArchiveItem] = []
    current_folder = ""
    row_kind_map: dict[str, tuple[str, str]] = {}

    log_queue: queue.Queue[tuple[str, str]] = queue.Queue()
    is_extracting = False
    dialog_open = False
    cancel_event = threading.Event()
    peak_saved_bytes = 0
    saved_lock = threading.Lock()
    active_explorer_req: tuple[str, str] | None = None
    last_completed_req: dict[tuple[str, str], tuple[int, float]] = {}
    last_opened_req: dict[tuple[str, str], float] = {}

    ARCHIVE_FILETYPES = [
        ("All Supported Archives", "*.zip;*.zip64;*.z01;*.rar;*.part*.rar;*.r00;*.7z;*.001"),
        ("ZIP Archives (*.zip, *.z01, *.zip.001)", "*.zip;*.zip64;*.z01;*.zip.001"),
        ("RAR Archives (*.rar, *.part*.rar, *.r00)", "*.rar;*.part*.rar;*.r00"),
        ("7-Zip Archives (*.7z, *.7z.001)", "*.7z;*.001"),
        ("All Files (*.*)", "*.*"),
    ]

    # --- Helpers ---
    def update_free_space() -> None:
        target = output_dir_var.get().strip() or current_archive_var.get().strip()
        if not target:
            free_space_var.set("Free: --")
            return
        try:
            mon = HeadroomMonitor()
            p = Path(target)
            while not p.exists() and p.parent != p:
                p = p.parent
            if p.exists():
                free_bytes = mon.get_free_space(p)
                free_space_var.set(f"Free: {_format_bytes_human(free_bytes)}")
        except Exception:
            free_space_var.set("Free: --")

    def refresh_tree() -> None:
        tree.delete(*tree.get_children())
        row_kind_map.clear()
        rows = _build_folder_view(current_items, current_folder, search_var.get())
        for kind, disp_name, sz_str, pk_str, type_str, _is_dir in rows:
            icon = "⬆ " if kind == "up" else ("📁 " if kind == "dir" else "📄 ")
            iid = tree.insert("", tk.END, values=(f"{icon}{disp_name}", sz_str, pk_str, type_str))
            row_kind_map[iid] = (kind, disp_name)

        loc = f"/{current_folder}" if current_folder else "/"
        if len(archive_queue) > 1:
            queue_lbl.configure(text=f"Queue: {len(archive_queue)} archives")
        else:
            queue_lbl.configure(text="")
        path_loc_lbl.configure(text=f"Inside: {loc}")

    def inspect_in_background(arch_path_str: str) -> None:
        status_var.set(f"Reading '{Path(arch_path_str).name}'...")
        summary_var.set("Inspecting archive...")

        def _worker() -> None:
            try:
                items, volumes = _inspect_archive_entries(arch_path_str, password=password_var.get() or None)
                total_sz = sum(i.size for i in items if not i.is_dir)
                total_pk = sum(i.packed_size for i in items if not i.is_dir)
                file_cnt = sum(1 for i in items if not i.is_dir)
                vol_note = f"{len(volumes)} volumes (auto-cleaned)" if len(volumes) > 1 else "Single volume"
                ready_suffix = f" ({len(volumes)} volumes)" if len(volumes) > 1 else ""

                def _apply() -> None:
                    nonlocal current_items, current_folder
                    current_items = items
                    current_folder = ""
                    search_var.set("")
                    volume_badge_var.set(vol_note)
                    summary_var.set(
                        f"{file_cnt} files  |  {_format_bytes_human(total_sz)} unpacked  |  {_format_bytes_human(total_pk)} packed"
                    )
                    status_var.set(f"Ready — {Path(arch_path_str).name}{ready_suffix}")
                    refresh_tree()

                root.after(0, _apply)
            except Exception as exc:
                def _err() -> None:
                    nonlocal current_items, current_folder
                    current_items = []
                    current_folder = ""
                    volume_badge_var.set("")
                    summary_var.set("Could not preview contents (you can still try extracting or enabling --recover)")
                    status_var.set(f"Preview note: {exc}")
                    refresh_tree()
                    log_queue.put(("INFO", f"Preview skipped for {Path(arch_path_str).name}: {exc}"))

                root.after(0, _err)

        threading.Thread(target=_worker, daemon=True).start()

    def load_archives(paths: list[str], append: bool = False, preview: bool = True) -> None:
        if is_extracting:
            return
        cleaned = [_norm_path(p) for p in paths if p and p.strip()]
        cleaned = [p for p in cleaned if Path(p).exists()]
        if not cleaned:
            return

        if append:
            combined = deduplicate_archive_inputs(archive_queue + cleaned)
            archive_queue.clear()
            archive_queue.extend(combined)
        else:
            archive_queue.clear()
            archive_queue.extend(deduplicate_archive_inputs(cleaned))

        primary = archive_queue[0]
        current_archive_var.set(primary)
        if not output_dir_var.get().strip() or not append:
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
            output_dir_var.set(default_out)
        update_free_space()
        if preview:
            inspect_in_background(primary)

    def browse_open(append: bool = False) -> None:
        if is_extracting:
            return
        filenames = filedialog.askopenfilenames(
            title="Add Archives to Queue" if append else "Open Archive",
            filetypes=ARCHIVE_FILETYPES,
        )
        if filenames:
            load_archives(list(filenames), append=append)

    def clear_loaded() -> None:
        if is_extracting:
            return
        nonlocal current_items, current_folder
        archive_queue.clear()
        current_archive_var.set("")
        output_dir_var.set("")
        volume_badge_var.set("")
        current_items = []
        current_folder = ""
        search_var.set("")
        summary_var.set("No archive loaded")
        status_var.set("Open or drag-and-drop an archive (.zip, .z01, .rar, .7z) to begin.")
        progress_bar.configure(value=0)
        speed_eta_var.set("")
        refresh_tree()
        update_free_space()

    def set_password_dialog() -> None:
        entered = simpledialog.askstring(
            "Archive Password",
            "Enter password for encrypted archives (leave blank to clear):",
            initialvalue=password_var.get(),
            show="*",
            parent=root,
        )
        if entered is not None:
            password_var.set(entered)
            if current_archive_var.get().strip():
                inspect_in_background(current_archive_var.get().strip())

    def test_archive() -> None:
        if is_extracting:
            return
        arch_p = current_archive_var.get().strip()
        if not arch_p:
            messagebox.showwarning("No Archive", "Open an archive first before testing.", parent=root)
            return

        status_var.set(f"Testing integrity of '{Path(arch_p).name}' (0-byte preflight)...")
        out_p = output_dir_var.get().strip() or None
        pwd_val = password_var.get() or None
        use_recover = recover_var.get()

        def _test_worker() -> None:
            report = run_gui_preflight(
                arch_p,
                output_dir=out_p,
                password=pwd_val,
                no_verify=False,
                recover=use_recover,
                check_output_collisions=False,
            )
            summary_line = report.format_summary()

            def _done() -> None:
                for warn in report.warnings:
                    log_queue.put(("INFO", warn))
                log_queue.put(("INFO", summary_line))
                if report.ok:
                    status_var.set(f"Test passed ({report.strategy}): '{Path(arch_p).name}' is intact.")
                    messagebox.showinfo(
                        "Archive Test Passed",
                        f"'{Path(arch_p).name}' passed preflight verification with 0 errors.\n\n{summary_line}",
                        parent=root,
                    )
                else:
                    err_text = "\n".join(report.errors)
                    status_var.set(f"Test failed for '{Path(arch_p).name}'.")
                    log_queue.put(("ERROR", f"Integrity test FAILED: {err_text}"))
                    messagebox.showerror(
                        "Archive Test Failed",
                        f"Issues found in '{Path(arch_p).name}':\n\n{err_text}\n\n{summary_line}",
                        parent=root,
                    )

            root.after(0, _done)

        threading.Thread(target=_test_worker, daemon=True).start()

    # --- Extraction Execution ---
    def start_extraction(
        dest_override: str | None = None,
        extract_here: bool = False,
    ) -> None:
        nonlocal is_extracting, peak_saved_bytes
        if is_extracting:
            return

        targets = list(archive_queue) if archive_queue else ([current_archive_var.get().strip()] if current_archive_var.get().strip() else [])
        targets = [t for t in targets if t]
        if not targets:
            messagebox.showwarning("Archive Required", "Please open an archive first.", parent=root)
            return

        for t in targets:
            if not Path(t).exists():
                messagebox.showerror("File Not Found", f"Archive file does not exist:\n{t}", parent=root)
                return

        if extract_here:
            output_dir_var.set(str(Path(targets[0]).resolve().parent))
            update_free_space()
        elif dest_override is not None:
            output_dir_var.set(dest_override)
            update_free_space()
        elif not output_dir_var.get().strip():
            output_dir_var.set(str(default_output_dir(targets[0])))
            update_free_space()

        # Prompt for password via shared preflight when encrypted and empty
        if not password_var.get() and preverify_var.get():
            probe = run_gui_preflight(
                targets[0],
                output_dir=None if extract_here else (output_dir_var.get().strip() or None),
                extract_here=extract_here,
                no_verify=True,
                recover=recover_var.get(),
                check_output_collisions=False,
            )
            if not probe.ok and any("password" in e.lower() or "encrypted" in e.lower() for e in probe.errors):
                entered = simpledialog.askstring(
                    "Archive Password Required",
                    f"'{Path(targets[0]).name}' is password-protected.\nEnter password:",
                    show="*",
                    parent=root,
                )
                if entered is None:
                    return
                password_var.set(entered)

        cancel_event.clear()
        peak_saved_bytes = 0
        peak_saved_var.set("Space Saved: 0 B")
        is_extracting = True
        _set_controls_extracting(True)
        progress_bar.configure(value=0)
        status_var.set("Initializing zero-space extraction...")

        threading.Thread(
            target=_extraction_worker,
            args=(targets, extract_here),
            daemon=True,
        ).start()

    def _set_controls_extracting(running: bool) -> None:
        state_idle = tk.DISABLED if running else tk.NORMAL
        state_run = tk.NORMAL if running else tk.DISABLED
        btn_open.configure(state=state_idle)
        btn_extract_to.configure(state=state_idle)
        btn_extract_here.configure(state=state_idle)
        btn_test.configure(state=state_idle)
        btn_clear.configure(state=state_idle)
        btn_cancel.configure(state=state_run)

    def _extraction_worker(targets: list[str], use_extract_here: bool = False) -> None:
        nonlocal is_extracting, peak_saved_bytes, active_explorer_req
        import time as _time
        out_p = output_dir_var.get().strip()
        pwd_val = password_var.get() or None
        is_dry = dry_run_var.get()
        no_ver = not preverify_var.get()
        use_recover = recover_var.get()

        from zeroextract.cli.main import extract_single_archive

        def record_space_saved(delta: int) -> None:
            nonlocal peak_saved_bytes
            if delta <= 0:
                return
            with saved_lock:
                peak_saved_bytes += delta
                total_saved = peak_saved_bytes
            root.after(0, lambda s=total_saved: peak_saved_var.set(f"Space Saved: {_format_bytes_human(s)}"))

        dry_summaries: list[str] = []

        class GuiUI(TerminalUI):
            def render_info(self, msg: str) -> None:
                log_queue.put(("INFO", msg))
                if msg.startswith("[Preflight]") or msg.startswith("First budget-exceeding point:"):
                    dry_summaries.append(msg)
                root.after(0, lambda m=msg: status_var.set(m))

            def render_error(self, msg: str) -> None:
                log_queue.put(("ERROR", msg))
                root.after(0, lambda m=msg: status_var.set(f"Error: {m}"))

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
                root.after(0, lambda p=pct: progress_bar.configure(value=p))
                root.after(0, lambda s=spd_str, e=eta_str: speed_eta_var.set(f"{s} | ETA: {e}"))
                if member_note:
                    root.after(0, lambda mn=member_note: status_var.set(mn))

        gui_ui = GuiUI(quiet=False)
        final_code = 0
        last_arch = targets[-1]

        try:
            for idx, arch_p in enumerate(targets):
                if cancel_event.is_set():
                    final_code = 130
                    break
                last_arch = arch_p
                if len(targets) > 1:
                    log_queue.put(("INFO", f"Processing archive {idx + 1}/{len(targets)}: {Path(arch_p).name}"))
                code = extract_single_archive(
                    archive_path_str=arch_p,
                    output_dir_str=None if use_extract_here else (out_p or None),
                    dry_run=is_dry,
                    no_verify=no_ver,
                    chunk_size=1048576,
                    min_headroom=10 * 1024 * 1024,
                    ui=gui_ui,
                    password=pwd_val,
                    cancel_event=cancel_event,
                    on_space_saved=record_space_saved,
                    recover=use_recover,
                    extract_here=use_extract_here,
                )
                if code != 0:
                    final_code = code
                    break

            if final_code == 0:
                root.after(0, lambda: progress_bar.configure(value=100))
                root.after(0, update_free_space)
                if is_dry:
                    dry_detail = "\n".join(dry_summaries) if dry_summaries else "Zero files written, archive untouched."
                    root.after(0, lambda: status_var.set("Dry-run complete (no files modified)."))
                    root.after(0, lambda d=dry_detail: messagebox.showinfo(
                        "Dry Run Complete",
                        f"Simulation passed with zero disk modifications.\n\n{d}",
                        parent=root,
                    ))
                else:
                    root.after(0, lambda: status_var.set(f"Extraction complete -> {out_p}"))
                    root.after(0, lambda: messagebox.showinfo(
                        "Extraction Complete",
                        f"Completed successfully. Output directory:\n{out_p}",
                        parent=root,
                    ))
            elif final_code == 130:
                pause_msg = _build_pause_status_text(last_arch)
                root.after(0, lambda m=pause_msg: status_var.set(m))
            else:
                fail_title = "Dry Run Failed" if is_dry else "Extraction Error"
                fail_msg = (
                    "Dry-run preflight simulation failed. Please check the Activity Log for details."
                    if is_dry
                    else "Archive extraction failed. Please check the Activity Log for details."
                )
                root.after(0, lambda: status_var.set(
                    "Dry-run halted with errors (see Activity Log)." if is_dry else "Extraction halted with errors (see Activity Log)."
                ))
                if not show_log_var.get():
                    root.after(0, lambda: (show_log_var.set(True), toggle_log_drawer()))
                root.after(0, lambda t=fail_title, m=fail_msg: messagebox.showerror(t, m, parent=root))
        except Exception as exc:
            final_code = 1
            log_queue.put(("ERROR", str(exc)))
            root.after(0, lambda: messagebox.showerror("Fatal Error", f"Unhandled exception: {exc}", parent=root))
        finally:
            if active_explorer_req is not None:
                last_completed_req[active_explorer_req] = (final_code, _time.time())
                active_explorer_req = None
            is_extracting = False
            cancel_event.clear()
            root.after(0, lambda: _set_controls_extracting(False))

    def on_cancel_clicked() -> None:
        if not is_extracting:
            return
        cancel_event.set()
        btn_cancel.configure(state=tk.DISABLED)
        status_var.set("Pausing safely (saving sidecar journal for resume)...")

    def open_extract_to_dialog() -> None:
        """WinRAR-style 'Extraction path and options' dialog."""
        nonlocal dialog_open, active_explorer_req
        if is_extracting or dialog_open:
            return
        if not current_archive_var.get().strip() and not archive_queue:
            messagebox.showwarning("No Archive", "Please open an archive first.", parent=root)
            return

        dialog_open = True
        dlg = tk.Toplevel(root)
        dlg.title("Extraction Path and Options")
        dlg.geometry("520x300")
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=BG)

        frm = ttk.Frame(dlg, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Destination path:", font=(FONT_FAMILY, 9, "bold")).pack(anchor="w")
        dest_row = ttk.Frame(frm)
        dest_row.pack(fill=tk.X, pady=(4, 12))
        dest_var = tk.StringVar(value=output_dir_var.get())
        dest_entry = ttk.Entry(dest_row, textvariable=dest_var)
        dest_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        def _pick_dest() -> None:
            d = filedialog.askdirectory(title="Select Destination Folder", parent=dlg)
            if d:
                dest_var.set(d)

        ttk.Button(dest_row, text="Browse...", command=_pick_dest).pack(side=tk.RIGHT)

        opts_box = ttk.LabelFrame(frm, text=" Options ", padding=10)
        opts_box.pack(fill=tk.X, pady=(0, 12))
        ttk.Checkbutton(opts_box, text="0-Byte Preflight Verification (check CRCs before modifying archive)", variable=preverify_var).pack(anchor="w", pady=2)
        ttk.Checkbutton(opts_box, text="Dry Run Simulation (test without writing or deleting)", variable=dry_run_var).pack(anchor="w", pady=2)
        ttk.Checkbutton(opts_box, text="Recover EOCD-less ZIP (--recover)", variable=recover_var).pack(anchor="w", pady=2)

        pwd_row = ttk.Frame(frm)
        pwd_row.pack(fill=tk.X, pady=(0, 14))
        ttk.Label(pwd_row, text="Password (optional):").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Entry(pwd_row, textvariable=password_var, show="*").pack(side=tk.LEFT, fill=tk.X, expand=True)

        btn_row = ttk.Frame(frm)
        btn_row.pack(fill=tk.X)

        def _close_dialog(started: bool = False) -> None:
            nonlocal dialog_open, active_explorer_req
            import time as _time
            dialog_open = False
            if active_explorer_req is not None and active_explorer_req[0] == "dialog":
                last_opened_req[active_explorer_req] = _time.time()
                if not started:
                    active_explorer_req = None
            dlg.destroy()

        def _ok() -> None:
            chosen = dest_var.get().strip()
            if not chosen:
                messagebox.showwarning("Destination Required", "Please enter a destination folder.", parent=dlg)
                return
            _close_dialog(started=True)
            start_extraction(dest_override=chosen)

        dlg.protocol("WM_DELETE_WINDOW", lambda: _close_dialog(started=False))
        ttk.Button(btn_row, text="Cancel", command=lambda: _close_dialog(started=False)).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(btn_row, text="Extract Now", style="Accent.TButton", command=_ok).pack(side=tk.RIGHT)
        dest_entry.focus_set()

    def extract_here() -> None:
        if not current_archive_var.get().strip() and not archive_queue:
            messagebox.showwarning("No Archive", "Please open an archive first.", parent=root)
            return
        target = archive_queue[0] if archive_queue else current_archive_var.get().strip()
        parent_dir = str(Path(target).resolve().parent)
        start_extraction(dest_override=parent_dir, extract_here=True)

    # --- Menu Bar ---
    menubar = tk.Menu(root)
    file_menu = tk.Menu(menubar, tearoff=0)
    file_menu.add_command(label="Open Archive...", accelerator="Ctrl+O", command=lambda: browse_open(False))
    file_menu.add_command(label="Add Archives to Queue...", command=lambda: browse_open(True))
    file_menu.add_separator()
    file_menu.add_command(label="Exit", command=root.destroy)
    menubar.add_cascade(label="File", menu=file_menu)

    cmd_menu = tk.Menu(menubar, tearoff=0)
    cmd_menu.add_command(label="Extract To...", accelerator="Alt+E", command=open_extract_to_dialog)
    cmd_menu.add_command(label="Extract Here", command=extract_here)
    cmd_menu.add_command(label="Test Archive", accelerator="Alt+T", command=test_archive)
    cmd_menu.add_separator()
    cmd_menu.add_command(label="Pause / Cancel", command=on_cancel_clicked)
    menubar.add_cascade(label="Commands", menu=cmd_menu)

    opt_menu = tk.Menu(menubar, tearoff=0)
    opt_menu.add_checkbutton(label="0-Byte Preflight Verification", variable=preverify_var)
    opt_menu.add_checkbutton(label="Dry Run Simulation", variable=dry_run_var)
    opt_menu.add_checkbutton(label="Recover EOCD-less ZIP", variable=recover_var)
    opt_menu.add_separator()
    opt_menu.add_command(label="Set Password...", command=set_password_dialog)
    menubar.add_cascade(label="Options", menu=opt_menu)

    help_menu = tk.Menu(menubar, tearoff=0)
    help_menu.add_command(
        label="About ZeroExtract",
        command=lambda: messagebox.showinfo(
            "About ZeroExtract",
            f"ZeroExtract v{__version__}\n\n"
            "In-place zero-extra-space archive extractor.\n"
            "Supports ZIP, ZIP64, Split ZIP (.z01/.zip.001), RAR, and 7z.",
            parent=root,
        ),
    )
    menubar.add_cascade(label="Help", menu=help_menu)
    root.config(menu=menubar)

    # --- Top WinRAR-style Toolbar ---
    toolbar = ttk.Frame(root, style="Toolbar.TFrame", padding=(10, 8))
    toolbar.pack(fill=tk.X)

    btn_open = ttk.Button(toolbar, text="📂 Open", style="Tool.TButton", command=lambda: browse_open(False))
    btn_open.pack(side=tk.LEFT, padx=(0, 4))

    btn_add_q = ttk.Button(toolbar, text="➕ Add Queue", style="Tool.TButton", command=lambda: browse_open(True))
    btn_add_q.pack(side=tk.LEFT, padx=(0, 10))

    btn_extract_to = ttk.Button(toolbar, text="📦 Extract To...", style="Accent.TButton", command=open_extract_to_dialog)
    btn_extract_to.pack(side=tk.LEFT, padx=(0, 6))

    btn_extract_here = ttk.Button(toolbar, text="⚡ Extract Here", style="Tool.TButton", command=extract_here)
    btn_extract_here.pack(side=tk.LEFT, padx=(0, 4))

    btn_test = ttk.Button(toolbar, text="🛡 Test", style="Tool.TButton", command=test_archive)
    btn_test.pack(side=tk.LEFT, padx=(0, 4))

    btn_pwd = ttk.Button(toolbar, text="🔑 Password", style="Tool.TButton", command=set_password_dialog)
    btn_pwd.pack(side=tk.LEFT, padx=(0, 4))

    btn_clear = ttk.Button(toolbar, text="🗑 Clear", style="Tool.TButton", command=clear_loaded)
    btn_clear.pack(side=tk.LEFT, padx=(0, 4))

    btn_cancel = ttk.Button(toolbar, text="⏸ Pause", style="Tool.TButton", state=tk.DISABLED, command=on_cancel_clicked)
    btn_cancel.pack(side=tk.RIGHT)

    ttk.Separator(root, orient="horizontal").pack(fill=tk.X)

    # --- Address & Filter Bar ---
    addr_bar = ttk.Frame(root, padding=(12, 8))
    addr_bar.pack(fill=tk.X)

    ttk.Label(addr_bar, text="Archive:").pack(side=tk.LEFT, padx=(0, 6))
    addr_entry = ttk.Entry(addr_bar, textvariable=current_archive_var)
    addr_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
    addr_entry.bind("<Return>", lambda _e: load_archives([current_archive_var.get()], append=False))

    vol_lbl = ttk.Label(addr_bar, textvariable=volume_badge_var, style="Muted.TLabel")
    vol_lbl.pack(side=tk.LEFT, padx=(0, 8))

    queue_lbl = ttk.Label(addr_bar, text="", style="Muted.TLabel")
    queue_lbl.pack(side=tk.LEFT, padx=(0, 8))

    ttk.Label(addr_bar, text="Filter:").pack(side=tk.LEFT, padx=(4, 4))
    search_entry = ttk.Entry(addr_bar, textvariable=search_var, width=18)
    search_entry.pack(side=tk.LEFT)
    search_var.trace_add("write", lambda *_args: refresh_tree())

    # Sub-bar showing current folder inside archive
    sub_bar = ttk.Frame(root, padding=(12, 0, 12, 4))
    sub_bar.pack(fill=tk.X)
    path_loc_lbl = ttk.Label(sub_bar, text="Inside: /", style="Muted.TLabel")
    path_loc_lbl.pack(side=tk.LEFT)

    # --- Archive Contents Browser (Treeview) ---
    browser_frame = ttk.Frame(root, padding=(12, 0, 12, 6))
    browser_frame.pack(fill=tk.BOTH, expand=True)

    cols = ("name", "size", "packed", "type")
    tree = ttk.Treeview(browser_frame, columns=cols, show="headings", selectmode="browse")
    tree.heading("name", text="Name", anchor="w")
    tree.heading("size", text="Size", anchor="e")
    tree.heading("packed", text="Packed", anchor="e")
    tree.heading("type", text="Type", anchor="w")

    tree.column("name", width=440, anchor="w")
    tree.column("size", width=110, anchor="e")
    tree.column("packed", width=110, anchor="e")
    tree.column("type", width=110, anchor="w")

    tree_scroll = ttk.Scrollbar(browser_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=tree_scroll.set)
    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def on_tree_double_click(_event=None) -> None:
        nonlocal current_folder
        sel = tree.selection()
        if not sel:
            return
        kind, disp_name = row_kind_map.get(sel[0], ("", ""))
        if kind == "up":
            if "/" in current_folder:
                current_folder = current_folder.rsplit("/", 1)[0]
            else:
                current_folder = ""
            refresh_tree()
        elif kind == "dir":
            current_folder = f"{current_folder}/{disp_name}" if current_folder else disp_name
            refresh_tree()

    tree.bind("<Double-1>", on_tree_double_click)

    # Drag & Drop on window
    if HAS_TKDND:
        try:
            root.drop_target_register(DND_FILES)  # type: ignore[attr-defined]
            root.dnd_bind(  # type: ignore[attr-defined]
                "<<Drop>>",
                lambda e: load_archives(_parse_drop_paths(e.data), append=False),
            )
        except Exception:
            pass

    # --- Collapsible Activity Log Drawer ---
    log_container = ttk.Frame(root, padding=(12, 0, 12, 6))
    log_text = tk.Text(log_container, height=7, font=("Consolas", 8), wrap="word", bg=SURFACE, fg=TEXT, relief="solid", bd=1)
    log_scroll = ttk.Scrollbar(log_container, orient="vertical", command=log_text.yview)
    log_text.configure(yscrollcommand=log_scroll.set)
    log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def toggle_log_drawer() -> None:
        if show_log_var.get():
            log_container.pack(fill=tk.X, before=bottom_bar)
        else:
            log_container.pack_forget()

    def append_log(message: str, level: str = "INFO") -> None:
        log_text.insert(tk.END, f"[{level}] {message}\n")
        log_text.see(tk.END)

    def check_log_queue() -> None:
        while not log_queue.empty():
            try:
                lvl, msg = log_queue.get_nowait()
                append_log(msg, lvl)
            except queue.Empty:
                break
        root.after(100, check_log_queue)

    # --- Bottom Progress & Status Bar ---
    bottom_bar = ttk.Frame(root, style="Surface.TFrame", padding=(12, 8))
    bottom_bar.pack(fill=tk.X, side=tk.BOTTOM)

    prog_row = ttk.Frame(bottom_bar, style="Surface.TFrame")
    prog_row.pack(fill=tk.X, pady=(0, 6))
    progress_bar = ttk.Progressbar(prog_row, mode="determinate")
    progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
    ttk.Label(prog_row, textvariable=speed_eta_var, style="Surface.TLabel").pack(side=tk.RIGHT)

    info_row = ttk.Frame(bottom_bar, style="Surface.TFrame")
    info_row.pack(fill=tk.X)
    ttk.Label(info_row, textvariable=status_var, style="Surface.TLabel").pack(side=tk.LEFT)
    ttk.Checkbutton(info_row, text="Log", variable=show_log_var, command=toggle_log_drawer).pack(side=tk.RIGHT, padx=(10, 0))
    ttk.Label(info_row, textvariable=peak_saved_var, style="Saved.TLabel").pack(side=tk.RIGHT, padx=(10, 0))
    ttk.Label(info_row, textvariable=free_space_var, style="Metric.TLabel").pack(side=tk.RIGHT, padx=(10, 0))
    ttk.Label(info_row, textvariable=summary_var, style="SurfaceMuted.TLabel").pack(side=tk.RIGHT, padx=(0, 12))

    # Keyboard shortcuts
    root.bind("<Control-o>", lambda _e: browse_open(False))
    root.bind("<Alt-e>", lambda _e: open_extract_to_dialog())
    root.bind("<Alt-t>", lambda _e: test_archive())

    # Initial load
    if initial_archive and initial_archive.strip():
        load_archives([initial_archive], append=False)
        if open_extract_dialog:
            root.after(150, open_extract_to_dialog)
    else:
        update_free_space()
    check_log_queue()

    if explorer_queue is not None:
        import time as _time
        pending: list[tuple[str, str]] = []

        def _pop_explorer_item() -> tuple[str, list[str], float | None]:
            action, paths = explorer_queue.get_nowait()
            req_ts: float | None = None
            meta_lock = getattr(explorer_queue, "_meta_lock", None)
            meta_times = getattr(explorer_queue, "_request_times", None)
            if meta_lock is not None and meta_times is not None:
                mkey = (action, tuple(paths))
                with meta_lock:
                    dq = meta_times.get(mkey)
                    if dq:
                        req_ts = dq.popleft()
                        if not dq:
                            meta_times.pop(mkey, None)
            return action, paths, req_ts

        def _should_enqueue(key: tuple[str, str, str], req_ts: float | None) -> bool:
            if any(
                _explorer_set_key(a, p) == key
                for a, p in pending
            ):
                return False
            if key == active_explorer_req and (is_extracting or dialog_open):
                return False

            action = key[0]
            if action in ("folder", "here", "test"):
                prev = last_completed_req.get(key)
                if prev is not None:
                    prev_code, finished_ts = prev
                    if req_ts is not None:
                        if req_ts <= finished_ts:
                            return False
                    elif prev_code == 0 and (_time.time() - finished_ts) < 1.5:
                        return False
                return True

            if action == "dialog":
                if dialog_open:
                    return False
                prev_ts = last_opened_req.get(key)
                if prev_ts is not None and req_ts is not None and req_ts <= prev_ts:
                    return False
                return True

            # "open"
            prev_ts = last_opened_req.get(key)
            if prev_ts is not None:
                check_ts = req_ts if req_ts is not None else _time.time()
                if (check_ts - prev_ts) < 1.5:
                    return False
            return True

        def poll_explorer() -> None:
            nonlocal active_explorer_req
            batch: list[tuple[str, list[str], float | None]] = []
            while not explorer_queue.empty():
                batch.append(_pop_explorer_item())

            for action, paths, req_ts in batch:
                existing_paths = [p for p in paths if Path(p).exists()]
                if not existing_paths:
                    continue
                for path in deduplicate_archive_inputs(existing_paths):
                    resolved = str(Path(path).resolve())
                    if not Path(resolved).exists():
                        continue
                    key = _explorer_set_key(action, resolved)
                    if _should_enqueue(key, req_ts):
                        pending.append((action, resolved))

            if pending and not is_extracting and not dialog_open:
                action, path = pending.pop(0)
                key = _explorer_set_key(action, path)
                immediate_run = action in ("here", "folder", "test")
                load_archives([path], append=False, preview=not immediate_run)
                root.deiconify()
                root.lift()
                dry_run_var.set(action == "test")
                if action == "open":
                    last_opened_req[key] = _time.time()
                elif action == "dialog":
                    active_explorer_req = key
                    open_extract_to_dialog()
                    if not dialog_open:
                        active_explorer_req = None
                elif action == "here":
                    active_explorer_req = key
                    extract_here()
                    if not is_extracting:
                        active_explorer_req = None
                elif action in ("folder", "test"):
                    active_explorer_req = key
                    start_extraction()
                    if not is_extracting:
                        active_explorer_req = None
            root.after(150, poll_explorer)

        root.after(0, poll_explorer)

    root.mainloop()
    return 0


__all__ = ["launch_gui", "run_gui_preflight"]
