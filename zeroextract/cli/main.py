"""Command-Line Interface entry point for ZeroExtract."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from typing import TYPE_CHECKING, Callable, Iterator, Sequence

from zeroextract import __version__
from zeroextract.app.preflight import PreflightReport, run_preflight
from zeroextract.cli.ui import TerminalUI
from zeroextract.cli.windows_setup import normalize_windows_path
from zeroextract.safety.exceptions import JournalError
from zeroextract.safety.journal import TransactionJournal

if TYPE_CHECKING:
    from zeroextract.formats.zip_reverse import ZipEntry


def create_parser() -> argparse.ArgumentParser:
    """Creates the command line argument parser."""
    parser = argparse.ArgumentParser(
        prog="zeroextract",
        description="ZeroExtract: In-place zero-extra-space archive extractor.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  zeroextract game.zip\n"
            "  zeroextract game.part01.rar -o D:\\Games\\Game\n"
            "  zeroextract game.7z --dry-run\n"
            "  zeroextract --gui"
        ),
    )
    parser.add_argument(
        "archive",
        nargs="*",
        help="Path to archive file(s) to extract (supports ZIP, RAR, 7z, multi-part ZIP, and TAR).",
    )
    parser.add_argument(
        "-p",
        "--password",
        dest="password",
        default=None,
        help="Password for encrypted archives (ZIP, RAR, or 7z).",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        dest="output_dir",
        default=None,
        help="Target output directory for extracted files.",
    )
    inspection = parser.add_mutually_exclusive_group()
    inspection.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate extraction without writing files or modifying archive.",
    )
    inspection.add_argument(
        "--list",
        action="store_true",
        help="List archive contents without writing or changing files.",
    )
    inspection.add_argument(
        "--restore-zip",
        dest="restore_zip",
        default=None,
        metavar="DEST",
        help="Rebuild a verified ZIP containing intact remaining members from a paused ZIP extraction.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output a JSON array with --list or --dry-run.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--keep-archive",
        action="store_true",
        help="Keep the original archive and use free disk space for all extracted files.",
    )
    mode.add_argument(
        "--reclaim-7z",
        action="store_true",
        help="Beta: permanently reclaim space from compatible 7z blocks. Use an existing output directory.",
    )
    mode.add_argument(
        "--reclaim-rar",
        action="store_true",
        help="Beta: permanently reclaim space from compatible RAR5 blocks. Use an existing output directory.",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip 0-byte preflight archive verification pass.",
    )
    parser.add_argument(
        "--recover",
        action="store_true",
        help="Attempt safe Local File Header recovery on EOCD-less ZIP archives without a journal.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1048576,
        help="Buffer and sparse deallocation chunk size in bytes (default: 1048576).",
    )
    parser.add_argument(
        "--min-headroom",
        type=int,
        default=10 * 1024 * 1024,
        help="Minimum free disk space cushion in bytes (default: 10485760).",
    )
    parser.add_argument(
        "--extract-here",
        action="store_true",
        help="Extract directly into the archive's parent directory instead of creating a subfolder.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch interactive desktop graphical user interface.",
    )
    parser.add_argument(
        "--extract-dialog",
        action="store_true",
        help="With --gui, open the Extraction Path and Options dialog immediately.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress interactive terminal output.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable detailed diagnostic messages.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


@contextmanager
def _acquire_archive_lock(archive_path: Path) -> Iterator[bool]:
    """Acquires a non-blocking per-archive OS lock to prevent concurrent multi-select races."""
    from zeroextract.safety.paths import collision_key

    digest = hashlib.sha256(collision_key(archive_path).encode("utf-8")).hexdigest()[:16]
    lock_path = Path(tempfile.gettempdir()) / f"zeroextract_{digest}.lock"
    fh = open(lock_path, "a+b")
    locked = False
    try:
        if sys.platform == "win32":
            import msvcrt
            fh.seek(0)
            if fh.tell() == 0 and os.fstat(fh.fileno()).st_size == 0:
                fh.write(b"0")
                fh.flush()
            fh.seek(0)
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                locked = True
            except OSError:
                locked = False
        else:
            import fcntl
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError:
                locked = False
        yield locked
    finally:
        if locked:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _normalize_path(path_str: str) -> str:
    """Normalizes path strings for the current platform."""
    if sys.platform == "win32":
        return normalize_windows_path(path_str)
    s = path_str.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        s = s[1:-1].strip()
    return s


def _render_preflight_report(report: PreflightReport, ui: TerminalUI) -> None:
    """Emits the structured preflight / dry-run summary and any warnings or errors."""
    for warning in report.warnings:
        ui.render_info(warning)
    ui.render_info(report.format_summary())
    if report.first_over_budget is not None:
        fob = report.first_over_budget
        vol_note = f" ({fob.volume_name})" if fob.volume_name else ""
        ui.render_info(
            f"First budget-exceeding point: step {fob.step_index}, member '{fob.member_name}'{vol_note}, "
            f"filesystem {fob.filesystem}: required {fob.required_bytes} bytes, "
            f"available {fob.available_bytes} bytes, shortage {fob.shortage_bytes} bytes"
            + (f" ({fob.reason})" if fob.reason else "")
        )


def extract_single_archive(
    archive_path_str: str,
    output_dir_str: str | None,
    dry_run: bool,
    no_verify: bool,
    chunk_size: int,
    min_headroom: int,
    ui: TerminalUI,
    password: str | None = None,
    cancel_event: threading.Event | None = None,
    on_space_saved: Callable[[int], None] | None = None,
    recover: bool = False,
    extract_here: bool = False,
    keep_archive: bool = False,
    reclaim_sevenz: bool = False,
    reclaim_rar: bool = False,
    on_preflight_complete: Callable[[PreflightReport], None] | None = None,
) -> int:
    """Executes the unified preflight and zero-extra-space extraction pipeline."""
    normalized_path = _normalize_path(archive_path_str)
    normalized_out = _normalize_path(output_dir_str) if output_dir_str is not None else None

    if not dry_run and not no_verify:
        ui.render_info(f"Running 0-byte preflight verification on {Path(normalized_path).name}...")

    report = run_preflight(
        normalized_path,
        output_dir=normalized_out,
        extract_here=extract_here,
        password=password,
        no_verify=no_verify,
        chunk_size=chunk_size,
        min_headroom=min_headroom,
        recover=recover,
        check_output_collisions=True,
        keep_archive=keep_archive,
        reclaim_sevenz=reclaim_sevenz,
        reclaim_rar=reclaim_rar,
    )

    if on_preflight_complete is not None:
        on_preflight_complete(report)

    if dry_run:
        _render_preflight_report(report, ui)
        if not report.ok:
            for err in report.errors:
                ui.render_error(err)
            return 1
        ui.render_info("Zero files written, archive untouched.")
        return 0

    for warning in report.warnings:
        ui.render_info(warning)

    if not report.ok:
        for err in report.errors:
            ui.render_error(err)
        return 1

    if report.strategy == "already_extracted":
        arch_name = Path(report.archive_path).name
        ui.render_info(
            f"Archive '{arch_name}' has already been completely extracted into '{report.output_dir}'."
        )
        return 0

    lock_path = Path(report.lock_target or report.archive_path)
    with _acquire_archive_lock(lock_path) as lock_acquired:
        if not lock_acquired:
            if keep_archive or reclaim_sevenz or reclaim_rar:
                ui.render_error("Another ZeroExtract process is extracting this archive. Try again when it is finished.")
                return 1
            ui.render_info(
                f"Another ZeroExtract process is already extracting "
                f"'{Path(report.archive_path).name}'; skipping duplicate launch."
            )
            return 0
        if report.strategy in ("sevenz_reclaim", "rar5_reclaim"):
            flag = "--reclaim-7z" if report.strategy == "sevenz_reclaim" else "--reclaim-rar"
            _, ordinary_resume = TransactionJournal.resolve_journal_path(report.archive_path, report.output_dir)
            if ordinary_resume:
                ui.render_error(f"Finish the existing extraction before using {flag}.")
                return 1
        elif report.strategy in ("external_7z", "sevenz_native"):
            from zeroextract.formats.sevenz_reclaim import reclaim_journal_path

            if os.path.lexists(reclaim_journal_path(report.archive_path)):
                ui.render_error("This archive has a 7z reclamation record. Use --reclaim-7z to resume.")
                return 1
        elif report.strategy == "external_rar":
            from zeroextract.formats.rar5_reclaim import reclaim_journal_path

            if os.path.lexists(reclaim_journal_path(report.archive_path)):
                ui.render_error("This archive has a RAR5 reclamation record. Use --reclaim-rar to resume.")
                return 1
        return _execute_from_preflight(
            report=report,
            no_verify=no_verify,
            chunk_size=chunk_size,
            min_headroom=min_headroom,
            ui=ui,
            password=password,
            cancel_event=cancel_event,
            on_space_saved=on_space_saved,
        )


def _execute_from_preflight(
    *,
    report: PreflightReport,
    no_verify: bool,
    chunk_size: int,
    min_headroom: int,
    ui: TerminalUI,
    password: str | None,
    cancel_event: threading.Event | None,
    on_space_saved: Callable[[int], None] | None,
) -> int:
    from zeroextract.formats import rar_store
    from zeroextract.formats.multi_volume import MultiVolumeStreamer
    from zeroextract.formats.rar_sparse import RarSparseExtractor
    from zeroextract.formats.sevenz_sparse import SevenZSparseExtractor
    from zeroextract.formats.zip_reverse import ZipEntry, ZipReverseExtractor

    archive_path = Path(report.archive_path)
    out_dir = Path(report.output_dir)

    if report.strategy == "zip_retain":
        try:
            from zeroextract.app.retain import extract_retained_zip

            count = extract_retained_zip(
                archive_path, out_dir, chunk_size=chunk_size, cushion=min_headroom,
                password=password, recover=any("(--recover)" in item for item in report.verified_items),
                cancel_event=cancel_event,
                progress=lambda name, done: ui.render_progress(
                    current_bytes=done,
                    total_bytes=max(1, report.total_uncompressed_bytes),
                    current_member=name,
                ),
            )
        except (InterruptedError, KeyboardInterrupt):
            ui.render_info("Extraction stopped. The original archive is unchanged.")
            return 130
        except Exception as exc:
            ui.render_error(f"Extraction failed: {exc}")
            return 1
        ui.render_info(f"Extracted {count} file(s) into '{out_dir}'. The archive was kept.")
        return 0

    if report.strategy in ("sevenz_reclaim", "rar5_reclaim"):
        is_7z_reclaim = report.strategy == "sevenz_reclaim"
        kind_label = "7z" if is_7z_reclaim else "RAR5"
        flag_name = "--reclaim-7z" if is_7z_reclaim else "--reclaim-rar"
        try:
            if is_7z_reclaim:
                from zeroextract.formats.sevenz_reclaim import extract_reclaim
            else:
                from zeroextract.formats.rar5_reclaim import extract_reclaim

            count = extract_reclaim(
                archive_path,
                out_dir,
                min_headroom=min_headroom,
                cancel_event=cancel_event,
                saved_cb=on_space_saved,
                progress_cb=lambda name, done, total: ui.render_progress(
                    current_bytes=done,
                    total_bytes=max(1, total),
                    current_member=name,
                ),
            )
        except (InterruptedError, KeyboardInterrupt):
            ui.render_info(f"Extraction paused. Resume with {flag_name} and the original destination.")
            return 130
        except Exception as exc:
            ui.render_error(f"{kind_label} reclamation failed: {exc}")
            return 1
        ui.render_info(
            f"Extracted {count} file(s) into '{out_dir}'. The {kind_label} archive was permanently changed."
        )
        return 0

    if report.strategy in ("sevenz_native", "tar_retain"):
        try:
            if report.strategy == "tar_retain":
                from zeroextract.formats.tar_native import extract_tar as extract_retained
            else:
                from zeroextract.formats.sevenz_native import extract_native as extract_retained

            count = extract_retained(
                archive_path, out_dir, cancel_event=cancel_event,
                progress_cb=lambda name, done, total, _packed: ui.render_progress(
                    current_bytes=done, total_bytes=max(1, total), current_member=name,
                ),
            )
        except (InterruptedError, KeyboardInterrupt):
            ui.render_info("Extraction stopped. The original archive is unchanged.")
            return 130
        except Exception as exc:
            ui.render_error(f"Extraction failed: {exc}")
            return 1
        ui.render_info(f"Extracted {count} file(s) into '{out_dir}'. The archive was kept.")
        return 0

    if report.strategy == "rar4_store":
        store_journal = Path(report.journal_path) if report.journal_path else rar_store.sidecar(archive_path)
        volumes = [] if report.is_resume else [Path(v) for v in report.volumes]
        try:
            files = rar_store.run_store(
                volumes,
                out_dir,
                store_journal,
                cushion=min_headroom,
                cancel=cancel_event,
                dry=False,
                saved=on_space_saved,
                batch_size=report.batch_size,
                progress=lambda name, done, total, _: ui.render_progress(
                    current_bytes=done,
                    total_bytes=max(1, total),
                    current_member=name,
                ),
            )
            label = "Store recovery" if report.is_resume else "RAR4 Store"
            ui.render_info(f"{label}: extracted {files} file(s) into '{out_dir}'.")
            return 0
        except (InterruptedError, KeyboardInterrupt):
            ui.render_info(
                f"Extraction paused/cancelled by user. '{archive_path.name}' may have been modified in-place; "
                f"keep extracted files in '{out_dir}', remaining archive parts, and '{store_journal}' together to resume."
            )
            return 130
        except Exception as exc:
            ui.render_error(str(exc))
            return 1

    if report.strategy == "multipart_zip":
        keep_archive = report.reclamation_mode == "retain_source"
        vol_sizes = [Path(v).stat().st_size if Path(v).exists() else 0 for v in report.volumes]
        streamer = MultiVolumeStreamer(first_volume_path=str(archive_path))
        try:
            ui.render_info(f"Extracting multi-volume ZIP sequence ({len(report.volumes)} volumes)...")

            def _on_vol_done(_path: str, idx: int) -> None:
                if on_space_saved is not None and 0 <= idx < len(vol_sizes) and vol_sizes[idx] > 0:
                    on_space_saved(vol_sizes[idx])

            streamer.extract_and_clean(
                out_dir,
                on_volume_done=_on_vol_done,
                cushion=min_headroom,
                verify_streams=not no_verify,
                cancel_event=cancel_event,
                journal_path=report.journal_path,
                keep_archive=keep_archive,
            )
            kept = " All archive parts were kept." if keep_archive else ""
            ui.render_info(f"Extraction complete for '{archive_path.name}'.{kept}")
            return 0
        except (InterruptedError, KeyboardInterrupt):
            if keep_archive:
                ui.render_info("Extraction stopped. The original archive parts are unchanged.")
                return 130
            j_note = (
                f"keep extracted files in '{out_dir}', remaining archive parts, and '{report.journal_path}' together to resume."
                if report.journal_path
                else "keep extracted files and remaining archive parts together."
            )
            ui.render_info(
                f"Extraction paused/cancelled by user. '{archive_path.name}' may have been modified in-place; "
                f"{j_note}"
            )
            return 130
        except Exception as exc:
            ui.render_error(f"Extraction failed: {exc}")
            return 1

    journal_file = (
        Path(report.journal_path)
        if report.journal_path
        else TransactionJournal.resolve_journal_path(archive_path, out_dir)[0]
    )
    journal = TransactionJournal(archive_path, journal_path=str(journal_file))
    try:
        journal_state = journal.load_or_create()
    except (OSError, JournalError, ValueError) as exc:
        ui.render_error(f"Cannot load or create resume journal '{journal_file}': {exc}")
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        external_total = report.total_uncompressed_bytes

        def external_progress(name: str, done: int, total: int, _packed: int) -> None:
            nonlocal external_total
            external_total = total
            if done < total:
                ui.render_progress(current_bytes=done, total_bytes=total, current_member=name)

        if report.strategy == "external_rar":
            if report.is_multi_volume:
                ui.render_info(
                    f"Extracting multi-volume RAR archive ({len(report.volumes)} volumes): {archive_path.name}..."
                )
            else:
                ui.render_info(f"Extracting RAR archive with source retention: {archive_path.name}...")
            rar_ext = RarSparseExtractor(
                archive_path,
                volumes=report.volumes if report.is_multi_volume else None,
            )

            extracted_count = rar_ext.extract(
                out_dir,
                progress_cb=external_progress,
                password=password,
                on_space_saved=on_space_saved,
                cancel_event=cancel_event,
                completed_members=journal.completed_members,
                on_member_committed=lambda member, sz, crc: journal.mark_completed(
                    member, sz, crc, flush=True
                ),
                on_volume_done=lambda path, idx: journal.mark_volume_unlinked(Path(path).name),
                reclaim_staging=journal.active_staging,
                on_member_staging=lambda stage_p: journal.record_staging(stage_p, flush=True),
            )
            journal.close(success=True)
            ui.render_progress(current_bytes=external_total, total_bytes=external_total, force=True)
            ui.render_info(
                f"Successfully extracted {extracted_count} files from '{archive_path.name}' into '{out_dir}'."
            )
            return 0

        if report.strategy == "external_7z":
            ui.render_info(f"Extracting 7z archive with source retention: {archive_path.name}...")
            sevenz_ext = SevenZSparseExtractor(archive_path)

            extracted_count = sevenz_ext.extract(
                out_dir,
                progress_cb=external_progress,
                password=password,
                on_space_saved=on_space_saved,
                cancel_event=cancel_event,
                completed_members=journal.completed_members,
                on_member_committed=lambda member, sz, crc: journal.mark_completed(
                    member, sz, crc, flush=True
                ),
                reclaim_staging=journal.active_staging,
                on_member_staging=lambda stage_p: journal.record_staging(stage_p, flush=True),
            )
            journal.close(success=True)
            ui.render_progress(current_bytes=external_total, total_bytes=external_total, force=True)
            ui.render_info(
                f"Successfully extracted {extracted_count} files from '{archive_path.name}' into '{out_dir}'."
            )
            return 0

        # Single-file ZIP / ZIP64 reverse extraction
        saved_entries = journal_state.get("planned_entries") or report.entries_preview
        if saved_entries:
            planned_zip_entries = [
                ZipEntry(
                    filename=d["filename"],
                    compression_method=d["compression_method"],
                    compressed_size=d["compressed_size"],
                    uncompressed_size=d["uncompressed_size"],
                    crc32=d["crc32"],
                    local_header_offset=d["local_header_offset"],
                    is_dir=d.get("is_dir", False),
                    flag_bits=d.get("flag_bits", 0),
                    mod_time=d.get("mod_time", 0),
                    mod_date=d.get("mod_date", 0),
                    external_attr=d.get("external_attr", 0),
                )
                for d in saved_entries
            ]
            extractor = ZipReverseExtractor(
                str(archive_path),
                chunk_size=chunk_size,
                entries=planned_zip_entries,
                password=password,
            )
            scanned = planned_zip_entries
            if not journal_state.get("planned_entries"):
                journal.set_planned_entries(saved_entries)
        else:
            extractor = ZipReverseExtractor(
                str(archive_path),
                chunk_size=chunk_size,
                password=password,
            )
            scanned = extractor.scan_central_directory()
            journal.set_planned_entries([
                {
                    "filename": e.filename,
                    "compression_method": e.compression_method,
                    "compressed_size": e.compressed_size,
                    "uncompressed_size": e.uncompressed_size,
                    "crc32": e.crc32,
                    "local_header_offset": e.local_header_offset,
                    "is_dir": e.is_dir,
                    "flag_bits": e.flag_bits,
                    "mod_time": e.mod_time,
                    "mod_date": e.mod_date,
                    "external_attr": e.external_attr,
                }
                for e in scanned
            ])

        pending_ids = journal_state.get("pending_zip_batch", [])
        if pending_ids:
            from zeroextract.app.zip_resume import verify_pending_zip_entries

            verified_pending = verify_pending_zip_entries(archive_path, out_dir, scanned, pending_ids)
            journal.resolve_zip_batch(verified_pending)

        completed_map = TransactionJournal.resolve_completed_entries(
            journal.completed_members,
            scanned,
        )
        ui.render_info(f"Extracting '{archive_path.name}' via reverse tail-truncation...")
        total_uncomp = sum(
            e.uncompressed_size
            for e in scanned
            if TransactionJournal.entry_record_id(e.filename, e.local_header_offset) not in completed_map
        )
        start_time = time.monotonic()
        completed_bytes = 0

        def zip_bytes_progress(chunk_delta: int, member_name: str) -> None:
            nonlocal completed_bytes
            completed_bytes += chunk_delta
            elapsed = max(0.001, time.monotonic() - start_time)
            speed = completed_bytes / elapsed
            rem = max(0, total_uncomp - completed_bytes)
            eta = (rem / speed) if speed > 0 else float("inf")
            ui.render_progress(
                current_bytes=min(completed_bytes, max(0, total_uncomp - 1)),
                total_bytes=max(1, total_uncomp),
                current_member=member_name,
                speed=speed,
                eta=eta,
            )

        from zeroextract.safety.publish import supports_batch_publication

        batch_callbacks = {}
        if supports_batch_publication(out_dir):
            batch_callbacks = {
                "on_batch_start": journal.begin_zip_batch,
                "on_batch_committed": journal.commit_zip_batch,
                "batch_min_headroom": min_headroom,
            }
        else:
            batch_callbacks["on_entry_extracted"] = lambda entry: journal.mark_completed(
                entry.filename,
                entry.uncompressed_size,
                entry.crc32,
                flush=True,
                record_id=TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset),
                local_header_offset=entry.local_header_offset,
            )

        extractor.extract(
            output_dir=str(out_dir),
            on_bytes_progress=zip_bytes_progress,
            cancel_event=cancel_event,
            on_space_saved=on_space_saved,
            completed_members=journal.completed_members if journal.completed_members else None,
            journal_path=journal_file,
            **batch_callbacks,
        )
        if total_uncomp > 0:
            elapsed = max(0.001, time.monotonic() - start_time)
            ui.render_progress(
                current_bytes=total_uncomp,
                total_bytes=total_uncomp,
                current_member="",
                speed=total_uncomp / elapsed,
                eta=0.0,
                force=True,
            )

        journal.close(success=True)
        ui.render_info(f"Extraction complete for '{archive_path.name}'.")
        return 0

    except (InterruptedError, KeyboardInterrupt):
        try:
            journal.close(success=False)
        except Exception:
            pass
        if report.strategy in ("external_rar", "external_7z"):
            in_place_note = f"'{archive_path.name}' was kept intact on disk; "
        elif report.strategy == "zip_reverse":
            in_place_note = f"'{archive_path.name}' was modified in-place; "
        else:
            in_place_note = f"'{archive_path.name}' may have been modified in-place; "
        ui.render_info(
            f"Extraction paused/cancelled by user. {in_place_note}"
            f"keep extracted files in '{out_dir}', remaining archive parts, and '{journal_file}' together to resume."
        )
        return 130
    except Exception as exc:
        try:
            journal.close(success=False)
        except Exception:
            pass
        ui.render_error(f"Extraction failed: {exc}")
        return 1


def _list_archives(targets: list[str], password: str | None, recover: bool, as_json: bool) -> int:
    from dataclasses import asdict
    from zeroextract.app.inspect import inspect_archive

    results = []
    exit_code = 0
    for target in targets:
        try:
            inspection = inspect_archive(target, password=password, recover=recover)
        except Exception as exc:
            exit_code = 1
            if as_json:
                results.append({"archive_path": target, "ok": False, "errors": [str(exc)]})
            else:
                sys.stderr.write(f"Could not list '{target}': {exc}\n")
            continue
        if as_json:
            results.append({
                "archive_path": inspection.archive_path,
                "format": inspection.kind,
                "ok": True,
                "entries": [asdict(entry) for entry in inspection.entries],
            })
        else:
            for entry in inspection.entries:
                name = entry.name if not entry.is_dir else entry.name.rstrip("/") + "/"
                sys.stdout.write(f"{entry.size:>12}  {name}\n")
    if as_json:
        sys.stdout.write(json.dumps(results) + "\n")
    return exit_code


def _restore_zip_command(
    targets: list[str],
    output_dir: str | None,
    extract_here: bool,
    destination: str,
    ui: TerminalUI,
) -> int:
    from zeroextract.app.zip_restore import restore_remaining_zip
    from zeroextract.formats.multi_volume import default_output_dir

    if len(targets) != 1:
        ui.render_error("--restore-zip accepts a single paused ZIP archive.")
        return 2
    arch = Path(targets[0])
    out_dir = (
        Path(_normalize_path(output_dir))
        if output_dir is not None
        else (arch.parent if extract_here else default_output_dir(arch))
    )
    dest = Path(_normalize_path(destination))
    with _acquire_archive_lock(arch) as lock_acquired:
        if not lock_acquired:
            ui.render_error("Another ZeroExtract process is using this archive. Try again when it is finished.")
            return 1
        try:
            restored_count = restore_remaining_zip(arch, out_dir, dest)
        except Exception as exc:
            ui.render_error(f"ZIP restore failed: {exc}")
            return 1
    ui.render_info(f"Restored {restored_count} member(s) into '{dest}'.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point function."""
    if argv is None:
        argv = sys.argv[1:]

    parser = create_parser()

    if not argv:
        parser.print_usage(sys.stderr)
        sys.stderr.write("zeroextract: error: the following arguments are required: archive\n")
        return 2

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    if args.json and not (args.list or args.dry_run):
        sys.stderr.write("zeroextract: error: --json requires --list or --dry-run\n")
        return 2

    if getattr(args, "gui", False):
        if args.list or args.json or args.reclaim_7z or args.reclaim_rar or args.restore_zip:
            sys.stderr.write(
                "zeroextract: error: --list, --json, --reclaim-7z, --reclaim-rar and --restore-zip are command-line options\n"
            )
            return 2
        try:
            from zeroextract.cli.gui import launch_gui
        except ModuleNotFoundError as exc:
            if exc.name != "zeroextract.cli.gui":
                raise
            sys.stderr.write("This build contains the command-line tool. Use the ZeroExtract desktop download for the GUI.\n")
            return 1
        from zeroextract.formats.multi_volume import deduplicate_archive_inputs

        gui_targets = (
            deduplicate_archive_inputs([_normalize_path(a) for a in args.archive])
            if args.archive
            else []
        )
        initial_arch = gui_targets[0] if gui_targets else None
        return launch_gui(
            initial_archive=initial_arch,
            open_extract_dialog=getattr(args, "extract_dialog", False),
            initial_keep_archive=args.keep_archive,
        )

    if not args.archive:
        parser.print_usage(sys.stderr)
        sys.stderr.write("zeroextract: error: the following arguments are required: archive\n")
        return 2

    if args.min_headroom < 0:
        sys.stderr.write(f"zeroextract: error: --min-headroom cannot be negative: {args.min_headroom}\n")
        return 2

    if args.chunk_size <= 0:
        sys.stderr.write(f"zeroextract: error: --chunk-size must be positive: {args.chunk_size}\n")
        return 2

    from zeroextract.formats.multi_volume import deduplicate_archive_inputs

    targets = deduplicate_archive_inputs([_normalize_path(a) for a in args.archive])
    if args.list:
        return _list_archives(targets, args.password, args.recover, args.json)

    ui = TerminalUI(stream=sys.stdout, quiet=args.quiet or args.json, verbose=args.verbose and not args.json)
    if args.restore_zip:
        if args.keep_archive or args.reclaim_7z or args.reclaim_rar:
            ui.render_error("--restore-zip cannot be combined with --keep-archive, --reclaim-7z, or --reclaim-rar.")
            return 2
        return _restore_zip_command(
            targets,
            args.output_dir,
            getattr(args, "extract_here", False),
            args.restore_zip,
            ui,
        )

    exit_code = 0
    reports = []
    for arch_str in targets:
        code = extract_single_archive(
            archive_path_str=arch_str,
            output_dir_str=args.output_dir,
            dry_run=args.dry_run,
            no_verify=args.no_verify,
            chunk_size=args.chunk_size,
            min_headroom=args.min_headroom,
            ui=ui,
            password=args.password,
            recover=args.recover,
            extract_here=getattr(args, "extract_here", False),
            keep_archive=args.keep_archive,
            reclaim_sevenz=args.reclaim_7z,
            reclaim_rar=args.reclaim_rar,
            on_preflight_complete=(lambda report: reports.append(report.to_dict())) if args.json else None,
        )
        if code != 0:
            exit_code = code

    if args.json:
        sys.stdout.write(json.dumps(reports) + "\n")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
