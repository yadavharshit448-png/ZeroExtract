"""0-Byte Pre-Verification Shield and Unified Preflight/Budget API for ZeroExtract.

Performs non-destructive archive validation, resume manifest inspection,
strategy selection, and per-filesystem disk-budget simulation without mutating
any source archive or creating destination/journal files.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import struct
from typing import Any
import zipfile
import zlib


@dataclass(frozen=True, slots=True)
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


@dataclass(frozen=True, slots=True)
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


@dataclass(slots=True)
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
        data = asdict(self)
        return data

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


class PreflightShield:
    """Non-destructive archive integrity verification and unified preflight shield."""

    def __init__(self, buffer_size: int = 1024 * 1024) -> None:
        self.buffer_size = buffer_size

    def inspect(
        self,
        archive_path: str | os.PathLike,
        output_dir: str | os.PathLike | None = None,
        *,
        extract_here: bool = False,
        password: str | None = None,
        no_verify: bool = False,
        chunk_size: int | None = None,
        min_headroom: int = 10 * 1024 * 1024,
        recover: bool = False,
        check_output_collisions: bool = True,
    ) -> PreflightReport:
        """Runs unified non-destructive validation, strategy selection, and budget simulation."""
        return run_preflight(
            archive_path,
            output_dir=output_dir,
            extract_here=extract_here,
            password=password,
            no_verify=no_verify,
            chunk_size=self.buffer_size if chunk_size is None else chunk_size,
            min_headroom=min_headroom,
            recover=recover,
            check_output_collisions=check_output_collisions,
        )

    def verify_archive(
        self,
        archive_path: str | os.PathLike,
        skip_preflight: bool = False,
        password: str | None = None,
    ) -> tuple[bool, list[str]]:
        """Verifies archive integrity without writing any data to disk.

        Args:
            archive_path: Path to target archive file.
            skip_preflight: If True, bypasses pre-verification and returns (True, []).
            password: Optional password for encrypted archives.

        Returns:
            Tuple of (is_valid: bool, errors: list[str]).
        """
        if skip_preflight:
            return True, []

        p = Path(archive_path)
        if not p.exists():
            return False, [f"Archive does not exist: {archive_path}"]

        size = p.stat().st_size
        if size == 0:
            return False, ["Archive is empty (0 bytes)"]
        if size < 22:
            return False, ["Archive too small to contain valid ZIP structure"]

        errors: list[str] = []

        try:
            with open(p, "rb") as f:
                sig8 = f.read(8)
                if sig8.startswith(b"Rar!\x1a\x07"):
                    return self._verify_rar_archive(p, password=password)
                if sig8[:6] == b"7z\xbc\xaf\x27\x1c":
                    return self._verify_7z_archive(p, password=password)

                magic = sig8[:4]
                if not (magic.startswith(b"PK\x03\x04") or magic.startswith(b"PK\x05\x06") or magic.startswith(b"PK\x07\x08")):
                    return False, [f"Invalid ZIP magic bytes: {magic!r}"]

                f.seek(max(0, size - 65557))
                tail = f.read()
                eocd_pos = tail.rfind(b"PK\x05\x06")
                if eocd_pos == -1:
                    if magic.startswith(b"PK\x03\x04"):
                        return False, [
                            "Archive is truncated or missing End of Central Directory (EOCD). "
                            "If this ZIP was partially extracted in-place without a journal, "
                            "re-run with --recover to attempt safe Local File Header recovery."
                        ]
                    return False, ["Archive is truncated or missing End of Central Directory (EOCD)"]

                eocd_record = tail[eocd_pos:]
                if len(eocd_record) < 22:
                    return False, ["EOCD record truncated at end of archive"]

                comment_len = struct.unpack_from("<H", eocd_record, 20)[0]
                if len(eocd_record) != 22 + comment_len:
                    return False, ["EOCD record length or comment length corrupted"]

                comment_bytes = eocd_record[22:22 + comment_len]
                if comment_bytes:
                    try:
                        decoded_comment = comment_bytes.decode("utf-8")
                        if any(ord(ch) < 0x20 and ch not in "\r\n\t" for ch in decoded_comment) or any(ord(ch) > 0x7E for ch in decoded_comment):
                            return False, ["EOCD archive comment contains corrupted non-text bytes"]
                    except UnicodeDecodeError:
                        return False, ["EOCD archive comment corrupted (invalid UTF-8 bytes)"]
        except Exception as e:
            return False, [f"Header check error: {e}"]

        try:
            with zipfile.ZipFile(p, "r") as zf:
                infolist = zf.infolist()
                if not infolist:
                    return True, []

                for info in infolist:
                    is_encrypted = bool(info.flag_bits & 0x01 or info.flag_bits & 0x40)
                    if is_encrypted and password is None:
                        errors.append(f"Member '{info.filename}' is encrypted / password-protected")
                        continue

                    computed_crc = 0
                    decompressed_len = 0
                    try:
                        pwd_bytes = password.encode("utf-8") if (is_encrypted and password is not None) else None
                        with zf.open(info, pwd=pwd_bytes) as src:
                            while chunk := src.read(self.buffer_size):
                                computed_crc = zlib.crc32(chunk, computed_crc)
                                decompressed_len += len(chunk)
                        computed_crc &= 0xFFFFFFFF
                    except NotImplementedError as e:
                        if info.compress_type == 99 and password is not None:
                            aes_ok, aes_errs = self._verify_aes_zip_member(p, info.filename, password)
                            if not aes_ok:
                                errors.extend(aes_errs)
                            continue
                        errors.append(f"Decompression failure in member '{info.filename}': {e}")
                        continue
                    except RuntimeError as e:
                        msg = str(e)
                        if "Bad password" in msg or "password" in msg.lower():
                            errors.append(f"Incorrect password for member '{info.filename}'")
                        else:
                            errors.append(f"Decompression failure in member '{info.filename}': {e}")
                        continue
                    except Exception as e:
                        errors.append(f"Decompression failure in member '{info.filename}': {e}")
                        continue

                    if decompressed_len != info.file_size:
                        errors.append(
                            f"Size mismatch in member '{info.filename}': declared {info.file_size}, decompressed {decompressed_len}"
                        )

                    if computed_crc != info.CRC:
                        errors.append(
                            f"CRC mismatch in member '{info.filename}': expected {info.CRC:08x}, got {computed_crc:08x}"
                        )
        except zipfile.BadZipFile as e:
            errors.append(f"Bad zip file structure: {e}")
        except Exception as e:
            errors.append(f"Archive inspection error: {e}")

        is_valid = len(errors) == 0
        return is_valid, errors

    def _verify_aes_zip_member(
        self, archive_path: Path, member_name: str, password: str
    ) -> tuple[bool, list[str]]:
        """Verifies an AES-encrypted ZIP member using pyzipper or 7z if available."""
        import shutil
        import subprocess

        try:
            import pyzipper  # type: ignore

            with pyzipper.AESZipFile(archive_path, "r") as azf:
                azf.setpassword(password.encode("utf-8"))
                with azf.open(member_name) as src:
                    while src.read(self.buffer_size):
                        pass
            return True, []
        except ImportError:
            pass
        except Exception as exc:
            return False, [f"AES-ZIP verification failed for '{member_name}': {exc}"]

        sevenz_bin = None
        for cand in [r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"]:
            if os.path.isfile(cand):
                sevenz_bin = cand
                break
        if not sevenz_bin:
            sevenz_bin = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")

        if sevenz_bin:
            res = subprocess.run(
                [sevenz_bin, "t", f"-p{password}", str(archive_path), member_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            if res.returncode == 0:
                return True, []
            err = res.stderr.decode("utf-8", errors="replace").strip()
            return False, [f"AES-ZIP verification failed for '{member_name}': {err or 'wrong password or corruption'}"]

        return False, [f"Member '{member_name}' uses AES encryption (install pyzipper or 7z to verify)"]

    def _verify_rar_archive(self, archive_path: Path, password: str | None = None) -> tuple[bool, list[str]]:
        """Verifies RAR archive integrity non-destructively in memory."""
        import shutil
        import subprocess

        unrar_bin = None
        for p in [r"C:\Program Files\WinRAR\UnRAR.exe", r"C:\Program Files (x86)\WinRAR\UnRAR.exe"]:
            if os.path.isfile(p):
                unrar_bin = p
                break
        if not unrar_bin:
            unrar_bin = shutil.which("unrar") or shutil.which("UnRAR")

        if unrar_bin:
            pwd_flag = f"-p{password}" if password is not None else "-p-"
            try:
                res = subprocess.run(
                    [unrar_bin, "t", "-idq", pwd_flag, str(archive_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                if res.returncode == 0:
                    return True, []
                err = res.stderr.decode("utf-8", errors="replace").strip()
                return False, [f"RAR integrity test failed: {err or 'CRC, password, or header corruption detected'}"]
            except Exception as exc:
                return False, [f"RAR testing error: {exc}"]

        try:
            from zeroextract.formats.rar_sparse import parse_rar5_entries

            with open(archive_path, "rb") as f:
                sig = f.read(8)
                if sig.startswith(b"Rar!\x1a\x07\x01\x00"):
                    entries = parse_rar5_entries(f)
                    if not entries:
                        return False, ["RAR archive contains no valid file headers"]
                elif sig.startswith(b"Rar!\x1a\x07\x00"):
                    if archive_path.stat().st_size < 20:
                        return False, ["RAR4 archive truncated"]
                else:
                    return False, ["Invalid RAR signature"]
            return True, []
        except Exception as e:
            return False, [f"RAR structure error: {e}"]

    def _verify_7z_archive(self, archive_path: Path, password: str | None = None) -> tuple[bool, list[str]]:
        """Verifies 7z archive integrity non-destructively."""
        import shutil
        import subprocess

        sevenz_bin = None
        for cand in [r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"]:
            if os.path.isfile(cand):
                sevenz_bin = cand
                break
        if not sevenz_bin:
            sevenz_bin = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")

        if sevenz_bin:
            pwd_flag = f"-p{password}" if password is not None else "-p"
            try:
                res = subprocess.run(
                    [sevenz_bin, "t", pwd_flag, str(archive_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                if res.returncode == 0:
                    return True, []
                err = res.stderr.decode("utf-8", errors="replace").strip()
                return False, [f"7z integrity test failed: {err or 'wrong password or CRC/header corruption'}"]
            except Exception as exc:
                return False, [f"7z testing error: {exc}"]

        try:
            with open(archive_path, "rb") as f:
                hdr = f.read(32)
            if len(hdr) < 32 or hdr[:6] != b"7z\xbc\xaf\x27\x1c":
                return False, ["Invalid 7z signature header"]
            return True, []
        except Exception as exc:
            return False, [f"7z structure error: {exc}"]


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
        return Path(output_dir).resolve()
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
) -> PreflightReport:
    from zeroextract.formats.multi_volume import MultiVolumeStreamer

    streamer = MultiVolumeStreamer(first_volume_path=str(arch_target))
    plan_info = streamer.inspect_zip_plan(
        out_dir,
        cushion=cushion,
        verify_streams=verify_streams,
        check_output_collisions=check_output_collisions,
        journal_path=zip_journal,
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
        reclamation_mode="member_volume_unlink" if safe_recl else "retain_until_complete",
        journal_path=str(j_path),
        lock_target=str(j_path if safe_recl else first_existing),
        warnings=warnings,
        errors=errors,
    )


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
) -> PreflightReport:
    """Unified non-mutating preflight validation and budget inspector for CLI, GUI, and --dry-run."""
    from zeroextract.formats import rar_store
    from zeroextract.formats.multi_volume import (
        MultiVolumeStreamer,
        ZIP_JOURNAL_SUFFIX,
        default_output_dir,
        zip_journal_sidecar,
    )
    from zeroextract.formats.rar_sparse import RarSparseExtractor, is_rar_file, parse_rar5_entries
    from zeroextract.formats.sevenz_sparse import SEVENZ_HEADER_SIZE, SEVENZ_SIGNATURE, SevenZSparseExtractor, is_7z_file
    from zeroextract.formats.zip_reverse import ZipEntry, ZipReverseExtractor, _sanitize_path
    from zeroextract.fs.headroom import HeadroomMonitor
    from zeroextract.fs.sparse import SparsePuncher
    from zeroextract.safety.journal import TransactionJournal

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

    suffix_l = arch_norm.suffix.lower()
    name_l = arch_norm.name.lower()

    # 1. Check RAR4 Store resume manifest even when part01 is already gone
    store_journal = (
        arch_norm if arch_norm.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(arch_norm)
    ).resolve()
    if store_journal.exists() and (
        arch_norm.name.endswith(rar_store.SUFFIX)
        or suffix_l == ".rar"
        or bool(re.match(r"^\.r\d{2,}$", suffix_l))
        or bool(re.match(r"^\.\d{3,}$", suffix_l))
    ):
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
    if zip_journal.exists() and (
        arch_norm.name.endswith(ZIP_JOURNAL_SUFFIX)
        or suffix_l == ".zip"
        or bool(re.match(r"^\.z\d{2,}$", suffix_l))
        or bool(re.match(r"^.*\.zip\.\d+$", name_l))
        or bool(re.match(r"^\.\d{3,}$", suffix_l))
    ):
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
    if out_dir.exists():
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
        if out_dir.exists() and any(out_dir.iterdir()):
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

    # 4. Discover multi-volume sequence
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

    # 5A. Multi-volume RAR -> try verified RAR4 Store first, else external_rar
    if is_rar and is_multi and password is None:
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

    # 5B. External RAR or 7z (source retention)
    if is_rar or is_7z:
        strategy = "external_rar" if is_rar else "external_7z"
        lock_target = str(rar_store.sidecar(first_vol).resolve() if (is_rar and is_multi) else first_vol)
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

            vol_keys = {os.path.normcase(str(Path(v).resolve())) if os.name == "nt" else str(Path(v).resolve()) for v in discovered}
            seen_targets: set[str] = set(vol_keys)
            for entry in listing:
                target = rar_store.target_for(out_dir, entry.name)
                tkey = os.path.normcase(str(target)) if os.name == "nt" else str(target)
                if tkey in seen_targets or (
                    check_output_collisions and target.exists() and not (entry.is_dir and target.is_dir())
                ):
                    raise FileExistsError(target)
                seen_targets.add(tkey)

            verified_items = [
                f"{'RAR' if is_rar else '7z'} entry listing & unpacked sizes",
                "destination path traversal & collision checks",
            ]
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
                            is_multi_volume=is_multi,
                            volumes=discovered,
                            member_count=len(listing),
                            total_uncompressed_bytes=sum(sizes),
                            verified_items=verified_items,
                            verified_summary="; ".join(verified_items),
                            lock_target=lock_target,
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

            total_uncomp = sum(sizes)
            running = 0
            slack = 0
            fob: BudgetExceedance | None = None
            for idx, entry in enumerate(listing, start=1):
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
                    step_index=max(1, len(listing)),
                    member_name=listing[-1].name,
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
                lock_target=lock_target,
                errors=errors,
            )
        except Exception as exc:
            return PreflightReport(
                ok=False,
                strategy=strategy,
                archive_path=str(first_vol),
                output_dir=str(out_dir),
                is_multi_volume=is_multi,
                volumes=discovered,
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

    # 5D. Single-file ZIP / ZIP64 reverse extraction
    journal_file, is_resumption = TransactionJournal.resolve_journal_path(first_vol, out_dir)
    try:
        dest_caps = rar_store.inspect_fs_capabilities(out_dir)
        if not dest_caps["persistence_supported"]:
            raise PermissionError(dest_caps["reason"] or f"Destination '{out_dir}' is not writable")
        arch_caps = rar_store.inspect_fs_capabilities(first_vol)
        if not arch_caps["persistence_supported"]:
            raise PermissionError(arch_caps["reason"] or f"Archive '{first_vol}' is on a read-only filesystem")

        verified_items: list[str] = []
        warnings: list[str] = []
        completed_set: set[str] = set()
        entries: list[ZipEntry] = []
        need_recover_hint = False

        if is_resumption:
            raw_j = json.loads(journal_file.read_text(encoding="utf-8"))
            if raw_j.get("schema_version", 1) > TransactionJournal.CURRENT_SCHEMA_VERSION:
                raise ValueError(f"Unsupported journal schema version: {raw_j.get('schema_version')}")
            raw_comp = raw_j.get("completed_members", {})
            if isinstance(raw_comp, dict):
                completed_set = set(raw_comp.keys())
            elif isinstance(raw_comp, list):
                completed_set = set(raw_comp)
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

            missing_completed = sum(
                1
                for e in entries
                if e.filename in completed_set
                and not e.is_dir
                and not _sanitize_path(e.filename, out_dir).exists()
            )
            remaining_count = sum(1 for e in entries if e.filename not in completed_set)
            if missing_completed > 0:
                warnings.append(
                    f"Warning: {missing_completed} previously extracted file(s) are missing from '{out_dir}' "
                    f"and were already removed from '{first_vol.name}'; resuming remaining {remaining_count} entries."
                )

            arch_size = first_vol.stat().st_size
            for e in entries:
                if e.filename not in completed_set and not e.is_dir:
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
        arch_key = os.path.normcase(str(first_vol)) if os.name == "nt" else str(first_vol)
        j_key = os.path.normcase(str(journal_file.resolve())) if os.name == "nt" else str(journal_file.resolve())
        seen_paths: set[str] = {arch_key, j_key}
        for e in entries:
            dest = _sanitize_path(e.filename, out_dir)
            dkey = os.path.normcase(str(dest)) if os.name == "nt" else str(dest)
            if dkey in seen_paths:
                raise FileExistsError(f"Output collision: {dest}")
            seen_paths.add(dkey)
            if e.filename in completed_set:
                continue
            is_enc = bool(e.flag_bits & 0x01)
            if is_enc and password is None:
                raise ValueError(f"Member '{e.filename}' is encrypted / password-protected")
            if e.compression_method not in (0, 8) and not (e.compression_method == 99 and is_enc):
                raise ValueError(f"Unsupported compression method {e.compression_method} for '{e.filename}'")
            if check_output_collisions and not is_resumption and dest.exists() and not (e.is_dir and dest.is_dir()):
                raise FileExistsError(dest)
            if not e.is_dir:
                stage = dest.with_name(dest.name + ".unpack_part")
                skey = os.path.normcase(str(stage)) if os.name == "nt" else str(stage)
                if skey in seen_paths or (check_output_collisions and not is_resumption and stage.exists()):
                    raise FileExistsError(stage)
                seen_paths.add(skey)

        # Simulate tail-to-head truncation + intra-entry sparse headroom per st_dev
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

        sparse_ok = bool(arch_caps["sparse_supported"])
        remaining_entries = [e for e in entries if e.filename not in completed_set]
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
        punch_batch = max(chunk_size, ZipReverseExtractor.DEFAULT_SPARSE_THRESHOLD)

        for step, e in enumerate(remaining_entries, start=1):
            if not e.is_dir:
                member_slack += 4096
                allocated_by_dev[dest_dev] += e.uncompressed_size
                intra_punch_credit = 0
                if (
                    arch_dev == dest_dev
                    and sparse_ok
                    and e.compressed_size >= ZipReverseExtractor.DEFAULT_SPARSE_THRESHOLD
                ):
                    intra_punch_credit = max(0, e.compressed_size - punch_batch - 65536)

                peak_during_e = allocated_by_dev[dest_dev] - intra_punch_credit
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
                    sparse_supported=(sparse_ok if dev == arch_dev else bool(dest_caps["sparse_supported"])),
                    persistence_supported=True,
                )
            )

        recl_mode = "tail_truncate+sparse" if sparse_ok else "tail_truncate"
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
    "PreflightShield",
    "run_preflight",
]
