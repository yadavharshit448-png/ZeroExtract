"""Application-layer preflight orchestration, format dispatch, and disk-budget simulation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from typing import Any

from zeroextract.app.inspect import (
    is_tar_archive_name,
    matches_multipart_zip_sidecar_candidate,
    matches_rar_store_sidecar_candidate,
)
from zeroextract.safety.paths import collision_key


@dataclass(frozen=True)
class BudgetExceedance:
    """First step during planned execution where a filesystem budget would be exceeded."""

    step_index: int
    member_name: str
    volume_name: str | None
    filesystem: str
    required_bytes: int
    available_bytes: int
    shortage_bytes: int
    reason: str = ""


@dataclass(frozen=True)
class FilesystemBudget:
    """Disk-space budget summary for a single filesystem (st_dev)."""

    filesystem: str
    st_dev: int
    available_bytes: int
    required_bytes: int
    peak_allocation_bytes: int
    reclaimed_bytes: int = 0
    sparse_supported: bool = False
    persistence_supported: bool = True


@dataclass
class PreflightReport:
    """Unified preflight validation and budget report shared by CLI, GUI, and --dry-run."""

    ok: bool
    strategy: str
    archive_path: str
    output_dir: str
    is_resume: bool = False
    is_multi_volume: bool = False
    volumes: list[str] = field(default_factory=list)
    member_count: int = 0
    total_uncompressed_bytes: int = 0
    verified_items: list[str] = field(default_factory=list)
    verified_summary: str = ""
    required_by_filesystem: dict[str, int] = field(default_factory=dict)
    available_by_filesystem: dict[str, int] = field(default_factory=dict)
    peak_allocation_by_filesystem: dict[str, int] = field(default_factory=dict)
    filesystem_budgets: list[FilesystemBudget] = field(default_factory=list)
    first_over_budget: BudgetExceedance | None = None
    reclamation_mode: str = "none"
    journal_path: str | None = None
    lock_target: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    need_recover_hint: bool = False
    batch_size: int | None = None
    entries_preview: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serializes report fields to a JSON-compatible dictionary."""
        return asdict(self)

    def format_summary(self) -> str:
        """Formats a concise human-readable preflight/dry-run summary."""
        arch_name = Path(self.archive_path).name if self.archive_path else "<unknown>"
        vol_part = f"Volumes: {len(self.volumes)}, " if self.is_multi_volume else ""
        verified = self.verified_summary or (", ".join(self.verified_items) if self.verified_items else "none")
        req_str = ", ".join(f"{fs}: {req} B" for fs, req in self.required_by_filesystem.items()) or "0 B"
        avail_str = ", ".join(f"{fs}: {avail} B" for fs, avail in self.available_by_filesystem.items()) or "unknown"
        if self.first_over_budget is not None:
            fob = self.first_over_budget
            vol_note = f" ({fob.volume_name})" if fob.volume_name else ""
            budget_str = (
                f"EXCEEDED at step {fob.step_index} '{fob.member_name}'{vol_note} on {fob.filesystem}: "
                f"needs {fob.required_bytes} B, {fob.available_bytes} B available "
                f"(short by {fob.shortage_bytes} B)"
            )
        else:
            budget_str = "within budget"
        resume_tag = " [resume]" if self.is_resume else ""
        return (
            f"[Preflight] {arch_name} | Strategy: {self.strategy}{resume_tag} ({self.reclamation_mode}) | "
            f"{vol_part}Members: {self.member_count}, uncompressed payload: {self.total_uncompressed_bytes} bytes | "
            f"Verified: {verified} | Required: [{req_str}] | Available: [{avail_str}] | Budget: {budget_str}"
        )


def _budget_exceedance_from_dict(raw: dict[str, Any] | None) -> BudgetExceedance | None:
    if raw is None:
        return None
    return BudgetExceedance(
        step_index=int(raw["step_index"]),
        member_name=str(raw["member_name"]),
        volume_name=raw.get("volume_name"),
        filesystem=str(raw["filesystem"]),
        required_bytes=int(raw["required_bytes"]),
        available_bytes=int(raw["available_bytes"]),
        shortage_bytes=int(raw["shortage_bytes"]),
        reason=str(raw.get("reason", "")),
    )


def _fs_budgets_from_list(
    raw_list: list[dict[str, Any]],
    *,
    sparse_supported_by_dev: dict[int, bool] | None = None,
    persistence_by_dev: dict[int, bool] | None = None,
) -> list[FilesystemBudget]:
    out: list[FilesystemBudget] = []
    for item in raw_list:
        dev = int(item["st_dev"])
        out.append(
            FilesystemBudget(
                filesystem=str(item["filesystem"]),
                st_dev=dev,
                available_bytes=int(item["available_bytes"]),
                required_bytes=int(item["required_bytes"]),
                peak_allocation_bytes=int(item["peak_allocation_bytes"]),
                reclaimed_bytes=int(item.get("reclaimed_bytes", 0)),
                sparse_supported=(sparse_supported_by_dev or {}).get(dev, False),
                persistence_supported=(persistence_by_dev or {}).get(dev, True),
            )
        )
    return out


def _is_real_binary(bin_path: str) -> bool:
    """True only when bin_path points to an actual executable file (not a bare test mock name)."""
    if not bin_path:
        return False
    if os.path.isfile(bin_path):
        return True
    if os.path.sep in bin_path or (os.path.altsep and os.path.altsep in bin_path):
        return os.path.exists(bin_path)
    return False


def _resolve_output_dir(
    raw_arch: Path,
    output_dir: str | os.PathLike | None,
    extract_here: bool,
    manifest_root: str | None = None,
) -> Path:
    from zeroextract.formats.multi_volume import default_output_dir

    if output_dir is not None:
        chosen = Path(output_dir)
        return chosen.absolute() if chosen.is_symlink() else chosen.resolve()
    if extract_here:
        return raw_arch.parent.resolve()
    if manifest_root is not None:
        return Path(manifest_root).resolve()
    return default_output_dir(raw_arch).resolve()


def _format_over_budget_error(fob: BudgetExceedance) -> str:
    vol_note = f" ({fob.volume_name})" if fob.volume_name else ""
    return (
        f"Insufficient disk space on {fob.filesystem} at step {fob.step_index} "
        f"('{fob.member_name}'{vol_note}): requires {fob.required_bytes} bytes, "
        f"{fob.available_bytes} available (short by {fob.shortage_bytes} bytes)."
    )


def _preflight_rar4_store(
    *,
    volumes: list[Path],
    out_dir: Path,
    store_journal: Path,
    cushion: int,
    batch_size: int | None,
    verify_committed: bool,
    fallback_arch: Path,
) -> PreflightReport:
    from zeroextract.formats import rar_store

    info = rar_store.preflight_store(
        volumes,
        out_dir,
        store_journal,
        cushion=cushion,
        batch_size=batch_size,
        verify_committed_outputs=verify_committed,
    )
    state = info["state"]
    vols = info["volumes"]
    budget: rar_store.HeadroomEstimate = info["budget"]
    fob = _budget_exceedance_from_dict(budget.first_over_budget)
    existing_arch = next((v for v in vols if v.exists()), store_journal if store_journal.exists() else fallback_arch)
    errors = [_format_over_budget_error(fob)] if fob is not None else []
    total_bytes = sum(m["size"] for m in state["members"])
    verified_items = list(info["verified_items"])

    return PreflightReport(
        ok=(fob is None),
        strategy="rar4_store",
        archive_path=str(existing_arch),
        output_dir=str(out_dir),
        is_resume=bool(info["resume"]),
        is_multi_volume=len(vols) > 1,
        volumes=[str(v) for v in vols],
        member_count=len(state["members"]),
        total_uncompressed_bytes=total_bytes,
        verified_items=verified_items,
        verified_summary="; ".join(verified_items),
        required_by_filesystem=dict(budget.required_by_filesystem),
        available_by_filesystem=dict(budget.available_by_filesystem),
        peak_allocation_by_filesystem=dict(budget.peak_by_filesystem),
        filesystem_budgets=_fs_budgets_from_list(budget.filesystem_budgets),
        first_over_budget=fob,
        reclamation_mode=info["reclamation_mode"],
        journal_path=str(store_journal),
        lock_target=str(store_journal),
        batch_size=state.get("batch_size", batch_size),
        errors=errors,
    )


def _preflight_multipart_zip(
    *,
    arch_target: Path,
    out_dir: Path | None,
    zip_journal: Path | None,
    cushion: int,
    verify_streams: bool,
    check_output_collisions: bool,
    keep_archive: bool = False,
) -> PreflightReport:
    from zeroextract.formats.multi_volume import MultiVolumeStreamer

    streamer = MultiVolumeStreamer(first_volume_path=str(arch_target))
    plan_info = streamer.inspect_zip_plan(
        out_dir,
        cushion=cushion,
        verify_streams=verify_streams,
        check_output_collisions=check_output_collisions,
        journal_path=zip_journal,
        keep_archive=keep_archive,
    )
    state = plan_info["state"]
    vols = plan_info["volumes"]
    budget = plan_info["budget"]
    fob = _budget_exceedance_from_dict(budget.first_over_budget)
    j_path: Path = plan_info["journal_path"]
    safe_recl = bool(plan_info["safe_reclamation"])
    first_existing = next((v.path for v in vols if Path(v.path).exists()), str(j_path))
    total_bytes = sum(m["uncompressed_size"] for m in state["members"] if not m["is_dir"])
    errors = [_format_over_budget_error(fob)] if fob is not None else []
    warnings = list(plan_info.get("unsafe_reasons", [])) if not safe_recl else []
    verified_items = list(plan_info["verified_items"])

    return PreflightReport(
        ok=(fob is None),
        strategy="multipart_zip",
        archive_path=str(first_existing),
        output_dir=str(plan_info["out_path"]),
        is_resume=bool(plan_info["resume"]),
        is_multi_volume=len(vols) > 1,
        volumes=[v.path for v in vols],
        member_count=len(state["members"]),
        total_uncompressed_bytes=total_bytes,
        verified_items=verified_items,
        verified_summary="; ".join(verified_items),
        required_by_filesystem=dict(budget.required_by_filesystem),
        available_by_filesystem=dict(budget.available_by_filesystem),
        peak_allocation_by_filesystem=dict(budget.peak_by_filesystem),
        filesystem_budgets=_fs_budgets_from_list(budget.filesystem_budgets),
        first_over_budget=fob,
        reclamation_mode=(
            "retain_source" if keep_archive else "member_volume_unlink" if safe_recl else "retain_until_complete"
        ),
        journal_path=None if keep_archive else str(j_path),
        lock_target=str(j_path),
        warnings=warnings,
        errors=errors,
    )


def _retained_budget(
    archive: Path,
    output: Path,
    strategy: str,
    members: list[tuple[str, int, bool]],
    cushion: int,
    verified: list[str],
) -> PreflightReport:
    """Budget for extraction that writes only to the destination filesystem."""
    from zeroextract.formats.rar_store import _existing_ancestor, inspect_fs_capabilities
    from zeroextract.fs.headroom import HeadroomMonitor

    caps = inspect_fs_capabilities(output)
    if not caps["persistence_supported"]:
        raise PermissionError(caps["reason"] or f"Destination '{output}' is not writable")
    label = caps["filesystem"]
    available = HeadroomMonitor().get_free_space(_existing_ancestor(output))
    payload = 0
    allocated = 0
    first_over = None
    for step, (name, size, is_dir) in enumerate(members, start=1):
        payload += 0 if is_dir else size
        allocated += (0 if is_dir else size) + 4096
        required = allocated + cushion
        if required > available and first_over is None:
            first_over = BudgetExceedance(
                step, name, archive.name, label, required, available, required - available,
                "Extracted files must fit while the archive stays intact",
            )
    required = allocated + cushion
    if required > available and first_over is None:
        first_over = BudgetExceedance(
            0, "<root>", archive.name, label, required, available, required - available,
        )
    return PreflightReport(
        ok=first_over is None,
        strategy=strategy,
        archive_path=str(archive),
        output_dir=str(output),
        volumes=[str(archive)],
        member_count=len(members),
        total_uncompressed_bytes=payload,
        verified_items=verified,
        required_by_filesystem={label: required},
        available_by_filesystem={label: available},
        peak_allocation_by_filesystem={label: allocated},
        filesystem_budgets=[
            FilesystemBudget(label, caps["st_dev"], available, required, allocated)
        ],
        first_over_budget=first_over,
        reclamation_mode="retain_source",
        lock_target=str(archive),
        errors=[_format_over_budget_error(first_over)] if first_over is not None else [],
    )


def _cannot_keep(archive: Path, output: Path, message: str) -> PreflightReport:
    return PreflightReport(
        ok=False,
        strategy="invalid",
        archive_path=str(archive),
        output_dir=str(output),
        errors=[message],
    )


def _preflight_block_reclaim(
    archive: Path,
    output: Path,
    cushion: int,
    *,
    strategy: str,
    kind_label: str,
    flag_name: str,
    reclamation_mode: str,
    journal_path_fn,
    inspect_fn,
    verified_label: str,
) -> PreflightReport:
    from zeroextract.formats.rar_store import _filesystem_label, load_manifest
    from zeroextract.safety.exceptions import SafetyError
    from zeroextract.safety.journal import TransactionJournal

    journal = journal_path_fn(archive)
    report = PreflightReport(
        ok=False,
        strategy=strategy,
        archive_path=str(archive),
        output_dir=str(output),
        is_resume=os.path.lexists(journal),
        reclamation_mode=reclamation_mode,
        journal_path=str(journal),
        lock_target=str(archive),
        volumes=[str(archive)],
        warnings=[f"This mode permanently changes the original {kind_label} archive."],
    )
    _, ordinary_resume = TransactionJournal.resolve_journal_path(archive, output)
    if ordinary_resume:
        report.errors.append(f"Finish the existing extraction before using {flag_name}.")
        return report
    try:
        space = inspect_fn(archive, output, min_headroom=cushion)
        label = _filesystem_label(output)
        required = space["required_bytes"]
        available = space["available_bytes"]
        peak_allocation = required - cushion
        report.ok = space["fits"]
        report.is_resume = space["resume"]
        report.member_count = space["members"]
        report.total_uncompressed_bytes = space["total_output_bytes"]
        report.verified_items = [verified_label]
        if report.is_resume:
            report.verified_items.append("completed output and remaining archive hashes")
        report.required_by_filesystem = {label: required}
        report.available_by_filesystem = {label: available}
        report.peak_allocation_by_filesystem = {label: peak_allocation}
        report.filesystem_budgets = [
            FilesystemBudget(
                label,
                output.stat().st_dev,
                available,
                required,
                peak_allocation,
                reclaimed_bytes=space["estimated_reclaim_bytes"],
                sparse_supported=True,
            )
        ]
        if not report.ok:
            report.first_over_budget = BudgetExceedance(
                0,
                f"{kind_label} extraction",
                archive.name,
                label,
                required,
                available,
                required - available,
            )
            report.errors.append(_format_over_budget_error(report.first_over_budget))
    except (OSError, ValueError, SafetyError, RuntimeError) as exc:
        report.errors.append(str(exc))
    return report


def _resolve_reclaim_output_dir(
    arch_norm: Path,
    reclaim_journal: Path,
    output_dir: str | os.PathLike | None,
    extract_here: bool,
    fallback: Path,
) -> Path:
    if output_dir is None and not extract_here and os.path.lexists(reclaim_journal):
        from zeroextract.formats import rar_store

        try:
            manifest_root = rar_store.load_manifest(reclaim_journal).get("root")
        except Exception:
            manifest_root = None
        if isinstance(manifest_root, str) and manifest_root:
            return _resolve_output_dir(arch_norm, None, False, manifest_root=manifest_root)
    return fallback


def run_preflight(
    archive_path: str | os.PathLike,
    output_dir: str | os.PathLike | None = None,
    *,
    extract_here: bool = False,
    password: str | None = None,
    no_verify: bool = False,
    chunk_size: int = 1048576,
    min_headroom: int = 10 * 1024 * 1024,
    recover: bool = False,
    check_output_collisions: bool = True,
    keep_archive: bool = False,
    reclaim_sevenz: bool = False,
    reclaim_rar: bool = False,
) -> PreflightReport:
    """Unified non-mutating preflight validation and budget inspector for CLI, GUI, and --dry-run."""
    from zeroextract.formats import rar_store
    from zeroextract.formats.external import (
        check_verified_completed,
        validate_external_targets,
    )
    from zeroextract.formats.multi_volume import (
        MultiVolumeStreamer,
        ZIP_JOURNAL_SUFFIX,
        zip_journal_sidecar,
    )
    from zeroextract.formats.rar_sparse import RarSparseExtractor, is_rar_file, parse_rar5_entries
    from zeroextract.formats.sevenz_sparse import (
        SEVENZ_HEADER_SIZE,
        SEVENZ_SIGNATURE,
        SevenZSparseExtractor,
        is_7z_file,
    )
    from zeroextract.formats.zip_reverse import (
        ZipEntry,
        ZipReverseExtractor,
        _sanitize_path,
        entry_has_intact_payload,
        validate_zip_output_collisions,
        verify_extracted_output,
    )
    from zeroextract.fs.headroom import HeadroomMonitor
    from zeroextract.safety.journal import TransactionJournal
    from zeroextract.safety.preverify import PreflightShield

    raw_arch = Path(archive_path)
    parent_resolved = raw_arch.parent.resolve() if raw_arch.parent.exists() else raw_arch.parent
    arch_norm = parent_resolved / raw_arch.name

    if min_headroom < 0:
        return PreflightReport(
            ok=False,
            strategy="invalid",
            archive_path=str(arch_norm),
            output_dir=str(_resolve_output_dir(arch_norm, output_dir, extract_here)),
            errors=[f"--min-headroom cannot be negative: {min_headroom}"],
        )
    if chunk_size <= 0:
        return PreflightReport(
            ok=False,
            strategy="invalid",
            archive_path=str(arch_norm),
            output_dir=str(_resolve_output_dir(arch_norm, output_dir, extract_here)),
            errors=[f"--chunk-size must be positive: {chunk_size}"],
        )

    # 1. Check RAR4 Store resume manifest even when part01 is already gone
    store_journal = (
        arch_norm if arch_norm.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(arch_norm)
    ).resolve()
    if store_journal.exists() and matches_rar_store_sidecar_candidate(arch_norm):
        if keep_archive:
            return _cannot_keep(
                arch_norm, _resolve_output_dir(arch_norm, output_dir, extract_here),
                "Resume the existing in-place extraction to finish this archive.",
            )
        try:
            manifest_root = None
            if output_dir is None and not extract_here:
                try:
                    manifest_root = rar_store.load_manifest(store_journal).get("root")
                except Exception:
                    manifest_root = None
            out_dir = _resolve_output_dir(arch_norm, output_dir, extract_here, manifest_root=manifest_root)
            batch_sz = min(rar_store.BATCH, max(rar_store.ALIGN, (chunk_size // rar_store.ALIGN) * rar_store.ALIGN))
            return _preflight_rar4_store(
                volumes=[],
                out_dir=out_dir,
                store_journal=store_journal,
                cushion=min_headroom,
                batch_size=batch_sz,
                verify_committed=not no_verify,
                fallback_arch=arch_norm,
            )
        except Exception as exc:
            out_dir = _resolve_output_dir(arch_norm, output_dir, extract_here)
            return PreflightReport(
                ok=False,
                strategy="rar4_store",
                archive_path=str(arch_norm),
                output_dir=str(out_dir),
                is_resume=True,
                journal_path=str(store_journal),
                lock_target=str(store_journal),
                errors=[str(exc)],
            )

    # 2. Check multipart ZIP resume manifest even when .z01 is already gone
    zip_journal = (
        arch_norm if arch_norm.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(arch_norm)
    ).resolve()
    if zip_journal.exists() and matches_multipart_zip_sidecar_candidate(arch_norm):
        if keep_archive:
            return _cannot_keep(
                arch_norm, _resolve_output_dir(arch_norm, output_dir, extract_here),
                "Resume the existing in-place extraction to finish this archive.",
            )
        try:
            resolved_out = None if (output_dir is None and not extract_here) else _resolve_output_dir(
                arch_norm, output_dir, extract_here
            )
            return _preflight_multipart_zip(
                arch_target=arch_norm,
                out_dir=resolved_out,
                zip_journal=zip_journal,
                cushion=min_headroom,
                verify_streams=not no_verify,
                check_output_collisions=check_output_collisions,
            )
        except Exception as exc:
            out_dir = _resolve_output_dir(arch_norm, output_dir, extract_here)
            return PreflightReport(
                ok=False,
                strategy="multipart_zip",
                archive_path=str(arch_norm),
                output_dir=str(out_dir),
                is_resume=True,
                journal_path=str(zip_journal),
                lock_target=str(zip_journal),
                errors=[str(exc)],
            )

    # 3. Validate non-resumed archive existence
    out_dir = _resolve_output_dir(arch_norm, output_dir, extract_here)
    if not raw_arch.exists():
        return PreflightReport(
            ok=False,
            strategy="invalid",
            archive_path=str(arch_norm),
            output_dir=str(out_dir),
            lock_target=str(arch_norm),
            errors=[f"Archive not found: '{raw_arch}'"],
        )

    arch_resolved = raw_arch.resolve()
    if out_dir.exists() or out_dir.is_symlink():
        if out_dir.is_symlink():
            return PreflightReport(
                ok=False,
                strategy="invalid",
                archive_path=str(arch_resolved),
                output_dir=str(out_dir),
                lock_target=str(arch_resolved),
                errors=[f"Output destination cannot be a symlink: {out_dir}"],
            )
        if not out_dir.is_dir():
            return PreflightReport(
                ok=False,
                strategy="invalid",
                archive_path=str(arch_resolved),
                output_dir=str(out_dir),
                lock_target=str(arch_resolved),
                errors=[f"Output destination is not a directory: {out_dir}"],
            )

    if arch_resolved.stat().st_size == 0:
        if not keep_archive and out_dir.exists() and any(out_dir.iterdir()):
            return PreflightReport(
                ok=True,
                strategy="already_extracted",
                archive_path=str(arch_resolved),
                output_dir=str(out_dir),
                verified_items=["0-byte source archive with populated destination directory"],
                verified_summary="Archive already extracted (0 bytes remaining)",
                reclamation_mode="none",
                lock_target=str(arch_resolved),
            )
        return PreflightReport(
            ok=False,
            strategy="invalid",
            archive_path=str(arch_resolved),
            output_dir=str(out_dir),
            lock_target=str(arch_resolved),
            errors=["Archive is empty (0 bytes)"],
        )

    # 4. TAR family files are extracted without modifying the source.
    if is_tar_archive_name(raw_arch):
        if reclaim_sevenz or reclaim_rar:
            flag = "--reclaim-7z" if reclaim_sevenz else "--reclaim-rar"
            kind = "7z" if reclaim_sevenz else "RAR5"
            return _cannot_keep(arch_resolved, out_dir, f"{flag} requires a single {kind} archive.")
        from zeroextract.formats.tar_native import plan_tar
        from zeroextract.safety.exceptions import SafetyError

        try:
            plan = plan_tar(raw_arch, out_dir, check_output_collisions=check_output_collisions)
            return _retained_budget(
                plan.archive, out_dir, "tar_retain",
                [(member.name, member.size, member.is_dir) for member in plan.members],
                min_headroom,
                ["TAR headers & compression stream integrity where available"],
            )
        except (OSError, ValueError, SafetyError) as exc:
            return PreflightReport(
                ok=False, strategy="tar_retain", archive_path=str(arch_resolved),
                output_dir=str(out_dir), lock_target=str(arch_resolved), errors=[str(exc)],
            )

    # Discover multi-volume sequence
    streamer = MultiVolumeStreamer(first_volume_path=str(arch_resolved))
    try:
        discovered = streamer.discover_volumes(str(arch_resolved))
    except Exception as exc:
        return PreflightReport(
            ok=False,
            strategy="invalid",
            archive_path=str(arch_resolved),
            output_dir=str(out_dir),
            lock_target=str(arch_resolved),
            errors=[str(exc)],
        )

    is_multi = len(discovered) > 1
    first_vol = Path(discovered[0]).resolve() if is_multi else arch_resolved
    is_rar = is_rar_file(first_vol)
    is_7z = is_7z_file(first_vol)

    if reclaim_sevenz and (not is_7z or is_multi or keep_archive or password is not None or raw_arch.is_symlink()):
        return _cannot_keep(
            first_vol, out_dir,
            "--reclaim-7z requires a direct path to a single, unencrypted 7z archive and cannot be combined with --keep-archive.",
        )
    if reclaim_rar and (not is_rar or is_multi or keep_archive or password is not None or raw_arch.is_symlink()):
        return _cannot_keep(
            first_vol, out_dir,
            "--reclaim-rar requires a direct path to a single, unencrypted RAR5 archive and cannot be combined with --keep-archive.",
        )
    if is_7z and not is_multi:
        from zeroextract.formats.sevenz_reclaim import inspect_reclaim, reclaim_journal_path

        reclaim_journal = reclaim_journal_path(first_vol)
        if os.path.lexists(reclaim_journal) and not reclaim_sevenz:
            return _cannot_keep(
                first_vol, out_dir,
                "This archive already has a 7z reclamation record. To verify or resume it, use "
                "--reclaim-7z with the original destination. Keep the archive, record, and output together.",
            )
        if reclaim_sevenz:
            reclaim_out = _resolve_reclaim_output_dir(arch_norm, reclaim_journal, output_dir, extract_here, out_dir)
            return _preflight_block_reclaim(
                first_vol,
                reclaim_out,
                min_headroom,
                strategy="sevenz_reclaim",
                kind_label="7z",
                flag_name="--reclaim-7z",
                reclamation_mode="sparse_7z_blocks",
                journal_path_fn=reclaim_journal_path,
                inspect_fn=inspect_reclaim,
                verified_label="7z layout, block integrity, and sparse reclaim plan",
            )
    if is_rar and not is_multi:
        from zeroextract.formats.rar5_reclaim import inspect_reclaim, reclaim_journal_path

        reclaim_journal = reclaim_journal_path(first_vol)
        if os.path.lexists(reclaim_journal) and not reclaim_rar:
            return _cannot_keep(
                first_vol, out_dir,
                "This archive already has a RAR5 reclamation record. To verify or resume it, use "
                "--reclaim-rar with the original destination. Keep the archive, record, and output together.",
            )
        if reclaim_rar:
            reclaim_out = _resolve_reclaim_output_dir(arch_norm, reclaim_journal, output_dir, extract_here, out_dir)
            return _preflight_block_reclaim(
                first_vol,
                reclaim_out,
                min_headroom,
                strategy="rar5_reclaim",
                kind_label="RAR5",
                flag_name="--reclaim-rar",
                reclamation_mode="sparse_rar5_blocks",
                journal_path_fn=reclaim_journal_path,
                inspect_fn=inspect_reclaim,
                verified_label="RAR5 layout, member integrity, and sparse reclaim plan",
            )

    # 5A. Multi-volume RAR -> try verified RAR4 Store first, else external_rar
    if is_rar and is_multi and password is None and not keep_archive:
        first_store_journal = rar_store.sidecar(first_vol).resolve()
        batch_sz = min(rar_store.BATCH, max(rar_store.ALIGN, (chunk_size // rar_store.ALIGN) * rar_store.ALIGN))
        try:
            return _preflight_rar4_store(
                volumes=[Path(v).resolve() for v in discovered],
                out_dir=out_dir,
                store_journal=first_store_journal,
                cushion=min_headroom,
                batch_size=batch_sz,
                verify_committed=not no_verify,
                fallback_arch=first_vol,
            )
        except rar_store.ExternalDecoderRequired:
            pass
        except Exception as exc:
            return PreflightReport(
                ok=False,
                strategy="rar4_store",
                archive_path=str(first_vol),
                output_dir=str(out_dir),
                is_multi_volume=is_multi,
                volumes=discovered,
                journal_path=str(first_store_journal),
                lock_target=str(first_store_journal),
                errors=[str(exc)],
            )

    # 5B. Decode independently stored 7z blocks without an external tool.
    if is_7z and not is_multi and password is None:
        from zeroextract.formats.sevenz_index import Unsupported7z
        from zeroextract.formats.sevenz_native import plan_native, verify_native
        from zeroextract.safety.exceptions import SafetyError

        _, has_external_resume = TransactionJournal.resolve_journal_path(first_vol, out_dir)
        if not has_external_resume:
            try:
                plan = plan_native(
                    first_vol, out_dir,
                    check_output_collisions=check_output_collisions,
                    check_disk_space=False,
                )
                report = _retained_budget(
                    first_vol,
                    out_dir,
                    "sevenz_native",
                    [
                        (member.name, member.stream.size if member.stream else 0, member.is_dir)
                        for member in plan.members
                    ],
                    min_headroom,
                    ["7z metadata & independent block layout"],
                )
                if report.ok and not no_verify:
                    verify_native(plan)
                    report.verified_items.append("all native 7z streams & CRC32 checks")
                return report
            except Unsupported7z:
                pass  # Delegate layouts outside the built-in reader to the external decoder.
            except (OSError, ValueError, SafetyError) as exc:
                return PreflightReport(
                    ok=False,
                    strategy="sevenz_native",
                    archive_path=str(first_vol),
                    output_dir=str(out_dir),
                    lock_target=str(first_vol),
                    errors=[str(exc)],
                )

    # 5C. External RAR or 7z (source retention)
    if is_rar or is_7z:
        strategy = "external_rar" if is_rar else "external_7z"
        lock_target = str(rar_store.sidecar(first_vol).resolve() if (is_rar and is_multi) else first_vol)
        journal_file, is_resumption = TransactionJournal.resolve_journal_path(first_vol, out_dir)
        try:
            engine = (
                RarSparseExtractor(first_vol, volumes=discovered if is_multi else None)
                if is_rar
                else SevenZSparseExtractor(first_vol)
            )
            listing = engine.get_entries(password=password)
            if not listing:
                raise ValueError(f"Archive contains no entries: {first_vol.name}")
            sizes = [e.unpacked_size if is_rar else e.size for e in listing if not e.is_dir]
            if any(sz < 0 for sz in sizes):
                raise ValueError("Cannot establish unpacked sizes for external decoder")

            completed_map: dict[str, Any] = {}
            owned_staging_keys: set[str] = set()
            ext_warnings: list[str] = []
            if is_resumption:
                raw_j = TransactionJournal.validate_existing_file(journal_file)
                completed_map = raw_j.get("completed_members", {})
                owned_staging_keys = {
                    collision_key(Path(p))
                    for p in raw_j.get("active_staging", [])
                }

            validate_external_targets(listing, out_dir, rar_store.target_for)
            vol_keys = {collision_key(Path(v)) for v in discovered}
            j_key = collision_key(journal_file)
            protected_keys = vol_keys | {j_key}
            remaining_entries = []
            for entry in listing:
                target = rar_store.target_for(out_dir, entry.name)
                if collision_key(target) in protected_keys:
                    raise FileExistsError(f"Output already exists: {target}")
                sz = entry.unpacked_size if is_rar else entry.size
                if is_resumption and check_verified_completed(
                    entry.name,
                    target,
                    sz,
                    completed_map,
                    is_dir=entry.is_dir,
                ):
                    continue
                if is_resumption and not entry.is_dir and entry.name in completed_map and not target.exists():
                    ext_warnings.append(
                        f"Completed output '{entry.name}' is missing from '{out_dir}'; re-extracting from retained source '{first_vol.name}'."
                    )
                if check_output_collisions and target.exists() and not (entry.is_dir and target.is_dir()):
                    raise FileExistsError(f"Output already exists: {target}")
                if not entry.is_dir:
                    stage = target.with_name(target.name + ".unpack_part")
                    if stage.exists():
                        if collision_key(stage) in owned_staging_keys:
                            ext_warnings.append(
                                f"Interrupted staging '{stage.name}' belongs to this resume session and will be replaced."
                            )
                        elif check_output_collisions:
                            raise FileExistsError(
                                f"Unowned staging file already exists: {stage} "
                                f"(remove or move it before retrying)"
                            )
                remaining_entries.append(entry)

            verified_items = [
                f"{'RAR' if is_rar else '7z'} entry listing & unpacked sizes",
                "destination path traversal & collision checks",
            ]
            if is_resumption:
                verified_items.append("external resume journal & verified completed outputs")
            bin_path = engine.unrar_bin if is_rar else engine.sevenz_bin
            if not no_verify:
                if _is_real_binary(bin_path):
                    shield = PreflightShield(buffer_size=chunk_size)
                    ok_v, errs_v = (
                        shield._verify_rar_archive(first_vol, password=password)
                        if is_rar
                        else shield._verify_7z_archive(first_vol, password=password)
                    )
                    if not ok_v:
                        return PreflightReport(
                            ok=False,
                            strategy=strategy,
                            archive_path=str(first_vol),
                            output_dir=str(out_dir),
                            is_resume=is_resumption,
                            is_multi_volume=is_multi,
                            volumes=discovered,
                            member_count=len(listing),
                            total_uncompressed_bytes=sum(
                                (e.unpacked_size if is_rar else e.size)
                                for e in remaining_entries
                                if not e.is_dir
                            ),
                            verified_items=verified_items,
                            verified_summary="; ".join(verified_items),
                            journal_path=str(journal_file),
                            lock_target=lock_target,
                            warnings=ext_warnings,
                            errors=errs_v,
                        )
                    verified_items.append(f"full {'unrar' if is_rar else '7z'} integrity & password verification")
                else:
                    if is_rar:
                        with open(first_vol, "rb") as f:
                            sig = f.read(8)
                        if sig.startswith(b"Rar!\x1a\x07\x01\x00"):
                            with open(first_vol, "rb") as f:
                                parse_rar5_entries(f)
                    else:
                        with open(first_vol, "rb") as f:
                            hdr = f.read(SEVENZ_HEADER_SIZE)
                        if len(hdr) < SEVENZ_HEADER_SIZE or hdr[:6] != SEVENZ_SIGNATURE:
                            raise ValueError("Invalid 7z signature header")
                    verified_items.append(
                        f"header check only ({'unrar' if is_rar else '7z'} binary not installed for stream CRC check)"
                    )
            else:
                verified_items.append("stream CRC check skipped (--no-verify)")

            dest_caps = rar_store.inspect_fs_capabilities(out_dir)
            if not dest_caps["persistence_supported"]:
                raise PermissionError(dest_caps["reason"] or f"Destination '{out_dir}' is not writable")

            existing_dest = rar_store._existing_ancestor(out_dir)
            dest_label = dest_caps["filesystem"]
            dest_dev = dest_caps["st_dev"]
            avail = HeadroomMonitor().get_free_space(existing_dest)

            rem_sizes = [(e.unpacked_size if is_rar else e.size) for e in remaining_entries if not e.is_dir]
            total_uncomp = sum(rem_sizes)
            running = 0
            slack = 0
            fob: BudgetExceedance | None = None
            for idx, entry in enumerate(remaining_entries, start=1):
                if entry.is_dir:
                    continue
                sz = entry.unpacked_size if is_rar else entry.size
                running += sz
                slack += 4096
                needed_now = running + slack + min_headroom
                if needed_now > avail and fob is None:
                    fob = BudgetExceedance(
                        step_index=idx,
                        member_name=entry.name,
                        volume_name=first_vol.name,
                        filesystem=dest_label,
                        required_bytes=needed_now,
                        available_bytes=avail,
                        shortage_bytes=needed_now - avail,
                        reason="External decoder retains sources; output exceeds available disk budget",
                    )

            required_total = total_uncomp + slack + min_headroom
            if required_total > avail and fob is None:
                fob = BudgetExceedance(
                    step_index=max(1, len(remaining_entries)),
                    member_name=remaining_entries[-1].name if remaining_entries else listing[-1].name,
                    volume_name=first_vol.name,
                    filesystem=dest_label,
                    required_bytes=required_total,
                    available_bytes=avail,
                    shortage_bytes=required_total - avail,
                    reason="External decoder allocation plus safety cushion exceeds available disk space",
                )

            errors = [_format_over_budget_error(fob)] if fob is not None else []
            return PreflightReport(
                ok=(fob is None),
                strategy=strategy,
                archive_path=str(first_vol),
                output_dir=str(out_dir),
                is_resume=is_resumption,
                is_multi_volume=is_multi,
                volumes=discovered,
                member_count=len(listing),
                total_uncompressed_bytes=total_uncomp,
                verified_items=verified_items,
                verified_summary="; ".join(verified_items),
                required_by_filesystem={dest_label: required_total},
                available_by_filesystem={dest_label: avail},
                peak_allocation_by_filesystem={dest_label: total_uncomp},
                filesystem_budgets=[
                    FilesystemBudget(
                        filesystem=dest_label,
                        st_dev=dest_dev,
                        available_bytes=avail,
                        required_bytes=required_total,
                        peak_allocation_bytes=total_uncomp,
                        reclaimed_bytes=0,
                        sparse_supported=bool(dest_caps["sparse_supported"]),
                        persistence_supported=True,
                    )
                ],
                first_over_budget=fob,
                reclamation_mode="retain_source",
                journal_path=str(journal_file),
                lock_target=lock_target,
                warnings=ext_warnings,
                errors=errors,
            )
        except Exception as exc:
            return PreflightReport(
                ok=False,
                strategy=strategy,
                archive_path=str(first_vol),
                output_dir=str(out_dir),
                is_resume=is_resumption,
                is_multi_volume=is_multi,
                volumes=discovered,
                journal_path=str(journal_file),
                lock_target=lock_target,
                errors=[str(exc)],
            )

    # 5C. Multipart ZIP
    if is_multi:
        try:
            return _preflight_multipart_zip(
                arch_target=first_vol,
                out_dir=out_dir,
                zip_journal=None,
                cushion=min_headroom,
                verify_streams=not no_verify,
                check_output_collisions=check_output_collisions,
                keep_archive=keep_archive,
            )
        except Exception as exc:
            return PreflightReport(
                ok=False,
                strategy="multipart_zip",
                archive_path=str(first_vol),
                output_dir=str(out_dir),
                is_multi_volume=True,
                volumes=discovered,
                lock_target=str(first_vol),
                errors=[str(exc)],
            )

    # 5D. Single-file ZIP / ZIP64
    journal_file, is_resumption = TransactionJournal.resolve_journal_path(first_vol, out_dir)
    if keep_archive and is_resumption:
        return _cannot_keep(first_vol, out_dir, "Resume the existing in-place extraction to finish this archive.")
    try:
        dest_caps = rar_store.inspect_fs_capabilities(out_dir)
        if not dest_caps["persistence_supported"]:
            raise PermissionError(dest_caps["reason"] or f"Destination '{out_dir}' is not writable")
        if not keep_archive:
            arch_caps = rar_store.inspect_fs_capabilities(first_vol)
            if not arch_caps["persistence_supported"]:
                raise PermissionError(arch_caps["reason"] or f"Archive '{first_vol}' is on a read-only filesystem")

        verified_items: list[str] = []
        warnings: list[str] = []
        completed_map: dict[str, dict[str, Any]] = {}
        verified_completed_ids: set[str] = set()
        entries: list[ZipEntry] = []

        if is_resumption:
            raw_j = TransactionJournal.validate_existing_file(journal_file)
            saved_entries = raw_j.get("planned_entries", [])
            if saved_entries:
                entries = [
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
                verified_items.append("resume journal & planned ZIP Central Directory entries")
            else:
                rev = ZipReverseExtractor(str(first_vol), chunk_size=chunk_size, password=password)
                try:
                    entries = rev.scan_central_directory()
                    verified_items.append("ZIP Central Directory scan on resume")
                except Exception:
                    if recover:
                        entries = rev.scan_local_headers_for_recovery()
                        verified_items.append("ZIP Local File Header scan (--recover)")
                    else:
                        raise

            completed_map = TransactionJournal.resolve_completed_entries(
                raw_j.get("completed_members", {}),
                entries,
            )

            arch_size = first_vol.stat().st_size
            missing_unrecoverable: list[str] = []
            reextract_from_archive: list[str] = []
            with open(first_vol, "rb") as arch_f:
                for e in entries:
                    rec_id = TransactionJournal.entry_record_id(e.filename, e.local_header_offset)
                    if rec_id not in completed_map:
                        continue
                    target = _sanitize_path(e.filename, out_dir)
                    meta = completed_map[rec_id]
                    has_meta = (
                        isinstance(meta, dict)
                        and "uncompressed_size" in meta
                        and not (
                            meta.get("uncompressed_size", 0) == 0
                            and meta.get("crc32", 0) == 0
                            and e.uncompressed_size > 0
                        )
                    )
                    exp_size = int(meta["uncompressed_size"]) if has_meta else e.uncompressed_size
                    exp_crc = int(meta.get("crc32", e.crc32)) if has_meta else e.crc32
                    if has_meta and (
                        exp_size != e.uncompressed_size
                        or (exp_crc & 0xFFFFFFFF) != (e.crc32 & 0xFFFFFFFF)
                    ):
                        raise ValueError(
                            f"Journal completion metadata mismatch for '{e.filename}'."
                        )

                    if verify_extracted_output(target, exp_size, exp_crc, is_dir=e.is_dir):
                        verified_completed_ids.add(rec_id)
                    elif entry_has_intact_payload(arch_f, e, arch_size):
                        reextract_from_archive.append(e.filename)
                    else:
                        missing_unrecoverable.append(e.filename)

            if missing_unrecoverable:
                return PreflightReport(
                    ok=False,
                    strategy="zip_reverse",
                    archive_path=str(first_vol),
                    output_dir=str(out_dir),
                    is_resume=True,
                    volumes=[str(first_vol)],
                    member_count=len(entries),
                    journal_path=str(journal_file),
                    lock_target=str(first_vol),
                    errors=[
                        f"Cannot safely resume '{first_vol.name}': {len(missing_unrecoverable)} previously "
                        f"completed file(s) are missing or modified in '{out_dir}' and were already removed "
                        f"from the archive (first: '{missing_unrecoverable[0]}'). Keep the archive, output "
                        f"folder, and journal '{journal_file.name}' together, or restore the missing output from a backup."
                    ],
                )

            pending_ids = raw_j.get("pending_zip_batch", [])
            if pending_ids:
                from zeroextract.app.zip_resume import verify_pending_zip_entries

                pending_complete = verify_pending_zip_entries(first_vol, out_dir, entries, pending_ids)
                verified_completed_ids.update(
                    TransactionJournal.entry_record_id(entry.filename, entry.local_header_offset)
                    for entry in pending_complete
                )
                verified_items.append("interrupted ZIP batch and verified published outputs")

            if reextract_from_archive:
                warnings.append(
                    f"Re-extracting {len(reextract_from_archive)} unverified/missing output(s) still present in '{first_vol.name}'."
                )
            if verified_completed_ids:
                verified_items.append("verified completed output sizes & CRC32s")

            for e in entries:
                rec_id = TransactionJournal.entry_record_id(e.filename, e.local_header_offset)
                if rec_id not in verified_completed_ids and not e.is_dir:
                    if e.local_header_offset + 30 > arch_size:
                        raise ValueError(
                            f"Archive '{first_vol.name}' is truncated before remaining entry '{e.filename}'."
                        )
        else:
            rev = ZipReverseExtractor(str(first_vol), chunk_size=chunk_size, password=password)
            if not no_verify:
                shield = PreflightShield(buffer_size=chunk_size)
                is_valid, errs = shield.verify_archive(first_vol, password=password)
                if not is_valid:
                    if recover:
                        entries = rev.scan_local_headers_for_recovery()
                        verified_items.extend([
                            "ZIP Local File Headers & entry boundaries (--recover)",
                            "all member stream decompression & CRC32 checks",
                        ])
                    else:
                        return PreflightReport(
                            ok=False,
                            strategy="zip_reverse",
                            archive_path=str(first_vol),
                            output_dir=str(out_dir),
                            is_resume=False,
                            volumes=[str(first_vol)],
                            lock_target=str(first_vol),
                            journal_path=str(journal_file),
                            errors=errs,
                            need_recover_hint=any("--recover" in e for e in errs),
                        )
                else:
                    entries = rev.scan_central_directory()
                    verified_items.extend([
                        "ZIP EOCD & Central Directory",
                        "all member stream decompression & CRC32 checks",
                    ])
            else:
                try:
                    entries = rev.scan_central_directory()
                    verified_items.append("ZIP EOCD & Central Directory metadata (CRC stream check skipped via --no-verify)")
                except Exception:
                    if recover:
                        entries = rev.scan_local_headers_for_recovery()
                        verified_items.append("ZIP Local File Headers & CRC32 checks (--recover)")
                    else:
                        raise

        # Validate paths, compression support, encryption, and output collisions
        validate_zip_output_collisions(
            entries,
            out_dir,
            archive_path=first_vol,
            journal_path=journal_file,
        )
        resolved_out = out_dir.resolve()
        out_exists = os.path.lexists(out_dir)
        parent_cache: dict[Path, Path] = {out_dir: resolved_out, resolved_out: resolved_out}
        for e in entries:
            dest = _sanitize_path(
                e.filename,
                out_dir,
                resolved_out=resolved_out,
                parent_cache=parent_cache,
                out_exists=out_exists,
            )
            rec_id = TransactionJournal.entry_record_id(e.filename, e.local_header_offset)
            if rec_id in verified_completed_ids:
                continue
            is_enc = bool(e.flag_bits & 0x01)
            if is_enc and password is None:
                raise ValueError(f"Member '{e.filename}' is encrypted / password-protected")
            if e.compression_method not in (0, 8) and not (e.compression_method == 99 and is_enc):
                raise ValueError(f"Unsupported compression method {e.compression_method} for '{e.filename}'")
            if out_exists and check_output_collisions and os.path.lexists(dest) and not (e.is_dir and dest.is_dir()):
                raise FileExistsError(f"Output already exists: {dest}")
            if not e.is_dir:
                stage = dest.with_name(dest.name + ".unpack_part")
                if out_exists and check_output_collisions and not is_resumption and os.path.lexists(stage):
                    raise FileExistsError(f"Output already exists: {stage}")

        if keep_archive:
            return _retained_budget(
                first_vol,
                out_dir,
                "zip_retain",
                [(entry.filename, entry.uncompressed_size, entry.is_dir) for entry in entries],
                min_headroom,
                verified_items,
            )

        # Simulate tail-to-head truncation after durable member completion per st_dev
        existing_dest = rar_store._existing_ancestor(out_dir)
        dest_dev = dest_caps["st_dev"]
        dest_label = dest_caps["filesystem"]
        arch_dev = arch_caps["st_dev"]
        arch_label = arch_caps["filesystem"]
        j_existing = rar_store._existing_ancestor(journal_file.parent)
        j_caps = rar_store.inspect_fs_capabilities(j_existing)
        j_dev = j_caps["st_dev"]
        j_label = j_caps["filesystem"]

        monitor = HeadroomMonitor()
        dev_labels: dict[int, str] = {dest_dev: dest_label, arch_dev: arch_label, j_dev: j_label}
        dev_avail: dict[int, int] = {
            dest_dev: monitor.get_free_space(existing_dest),
        }
        if arch_dev not in dev_avail:
            dev_avail[arch_dev] = monitor.get_free_space(first_vol.parent)
        if j_dev not in dev_avail:
            dev_avail[j_dev] = monitor.get_free_space(j_existing)

        remaining_entries = [
            e
            for e in entries
            if TransactionJournal.entry_record_id(e.filename, e.local_header_offset) not in verified_completed_ids
        ]
        entries_preview = [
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
            for e in entries
        ]

        allocated_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        peak_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        reclaimed_by_dev: dict[int, int] = {d: 0 for d in dev_labels}
        fob: BudgetExceedance | None = None

        j_est = max(4096, len(json.dumps(entries_preview).encode("utf-8")) * 2 + 4096)
        if not is_resumption:
            allocated_by_dev[j_dev] += j_est
            peak_by_dev[j_dev] = max(peak_by_dev[j_dev], allocated_by_dev[j_dev])

        curr_arch_size = first_vol.stat().st_size
        member_slack = 0

        for step, e in enumerate(remaining_entries, start=1):
            if not e.is_dir:
                member_slack += 4096
                allocated_by_dev[dest_dev] += e.uncompressed_size
                peak_during_e = allocated_by_dev[dest_dev]
                if peak_during_e > peak_by_dev[dest_dev]:
                    peak_by_dev[dest_dev] = peak_during_e

                needed_now = peak_during_e + member_slack + min_headroom
                if needed_now > dev_avail[dest_dev] and fob is None:
                    fob = BudgetExceedance(
                        step_index=step,
                        member_name=e.filename,
                        volume_name=first_vol.name,
                        filesystem=dest_label,
                        required_bytes=needed_now,
                        available_bytes=dev_avail[dest_dev],
                        shortage_bytes=needed_now - dev_avail[dest_dev],
                        reason="ZIP member output exceeds available disk budget before tail truncation",
                    )

            if curr_arch_size > e.local_header_offset:
                freed = curr_arch_size - e.local_header_offset
                curr_arch_size = e.local_header_offset
                allocated_by_dev[arch_dev] -= freed
                reclaimed_by_dev[arch_dev] += freed

        peak_dest = max(0, peak_by_dev[dest_dev])
        required_dest = peak_dest + member_slack + min_headroom
        if required_dest > dev_avail[dest_dev] and fob is None:
            fob = BudgetExceedance(
                step_index=max(1, len(remaining_entries)),
                member_name=remaining_entries[-1].filename if remaining_entries else "<root>",
                volume_name=first_vol.name,
                filesystem=dest_label,
                required_bytes=required_dest,
                available_bytes=dev_avail[dest_dev],
                shortage_bytes=required_dest - dev_avail[dest_dev],
                reason="Peak allocation plus safety cushion exceeds available disk space",
            )
        if j_dev != dest_dev and peak_by_dev[j_dev] > dev_avail[j_dev] and fob is None:
            fob = BudgetExceedance(
                step_index=0,
                member_name="<journal>",
                volume_name=first_vol.name,
                filesystem=j_label,
                required_bytes=peak_by_dev[j_dev],
                available_bytes=dev_avail[j_dev],
                shortage_bytes=peak_by_dev[j_dev] - dev_avail[j_dev],
                reason="Journal metadata exceeds available disk space",
            )

        req_by_fs: dict[str, int] = {}
        avail_by_fs: dict[str, int] = {}
        peak_by_fs: dict[str, int] = {}
        fs_budgets: list[FilesystemBudget] = []
        for dev, label in dev_labels.items():
            if dev == dest_dev:
                req = required_dest
                pk = peak_dest
            elif dev == j_dev:
                req = max(0, peak_by_dev[j_dev])
                pk = max(0, peak_by_dev[j_dev])
            else:
                req = 0
                pk = 0
            req_by_fs[label] = req_by_fs.get(label, 0) + req
            avail_by_fs[label] = dev_avail[dev]
            peak_by_fs[label] = peak_by_fs.get(label, 0) + pk
            fs_budgets.append(
                FilesystemBudget(
                    filesystem=label,
                    st_dev=dev,
                    available_bytes=dev_avail[dev],
                    required_bytes=req,
                    peak_allocation_bytes=pk,
                    reclaimed_bytes=reclaimed_by_dev.get(dev, 0),
                    sparse_supported=bool(dest_caps["sparse_supported"]) if dev != arch_dev else False,
                    persistence_supported=True,
                )
            )

        recl_mode = "tail_truncate"
        total_uncomp = sum(e.uncompressed_size for e in remaining_entries if not e.is_dir)
        errors = [_format_over_budget_error(fob)] if fob is not None else []
        return PreflightReport(
            ok=(fob is None),
            strategy="zip_reverse",
            archive_path=str(first_vol),
            output_dir=str(out_dir),
            is_resume=is_resumption,
            is_multi_volume=False,
            volumes=[str(first_vol)],
            member_count=len(entries),
            total_uncompressed_bytes=total_uncomp,
            verified_items=verified_items,
            verified_summary="; ".join(verified_items),
            required_by_filesystem=req_by_fs,
            available_by_filesystem=avail_by_fs,
            peak_allocation_by_filesystem=peak_by_fs,
            filesystem_budgets=fs_budgets,
            first_over_budget=fob,
            reclamation_mode=recl_mode,
            journal_path=str(journal_file),
            lock_target=str(first_vol),
            warnings=warnings,
            errors=errors,
            entries_preview=entries_preview,
        )
    except Exception as exc:
        return PreflightReport(
            ok=False,
            strategy="zip_reverse",
            archive_path=str(first_vol),
            output_dir=str(out_dir),
            is_resume=is_resumption,
            volumes=[str(first_vol)],
            journal_path=str(journal_file),
            lock_target=str(first_vol),
            errors=[str(exc)],
        )


__all__ = [
    "BudgetExceedance",
    "FilesystemBudget",
    "PreflightReport",
    "run_preflight",
]
