# Changelog

All notable changes to ZeroExtract are documented in this file.

## [Unreleased]

### Website & Release Ops
- Switched live production website (`docs/`, hosted on Vercel at `https://zeroextract.vercel.app/`) to **V14 Daylight Atelier** with synchronized `v0.4.0` release metadata and SHA-256 verification.
- Saved all 15 website iterations (`v1`–`v15`) alongside the outgoing `classic-live` snapshot inside the isolated ICM-managed `previews/` archive (`previews/CONTEXT.md`), locking `classic-live`, `v12`, and `v14`.
- Fixed `.vercelignore` (`!/docs`, `!/docs/**`) for Vercel CLI deployments, disabled legacy GitHub Pages hosting in favor of Vercel, and hardened macOS CI `hdiutil attach`/`detach` retries in `.github/workflows/release.yml`.
- Updated `SECURITY.md`, `README.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, and `MANIFEST.in` (`prune previews`).

## [v0.4.0] - 2026-12-08

### Changes
- feat: add RAR5/7z block reclaim, ZIP restore, and small-file ZIP speedup (`ec85a72`)
- Improve bounded ZIP batch throughput (`fbe1546`)
- Add verified ZIP resume restoration helper (`2e4e7e3`)
- Expose verified 7z reclamation as a guarded CLI beta (`41f1583`)
- Integrate batched ZIP extraction and native archive inspection (`21ff898`)
- Calculate reclaim resume budget from allocated ranges (`135bbbc`)
- Add conservative RAR5 member extent scanner (`f9700e6`)
- Harden 7z reclaim verification and interrupted staging (`f2b8297`)
- Skip sparse 7z tests on unsupported platforms (`b65eb7a`)
- Add opt-in recoverable 7z block reclamation (`e4c1be4`)
- Exercise ZIP failure and recovery across batch checkpoints (`d3b99ce`)
- Add source-preserving TAR family extraction (`3575165`)
- Allow ZIP batch resume after interrupted staging (`0d882da`)
- Package portable Windows desktop app (`79cba32`)
- Preserve every split ZIP part in keep mode (`2f3f09a`)
- Journal bounded ZIP batch progress and recovery (`cb50908`)
- Test native 7z disk space preflight (`acdffdd`)
- Add verified source-preserving native 7z extraction (`21b3f1e`)
- Keep original ZIPs and compare desktop space requirements (`6fbcdb6`)
- Build lightweight standalone Windows CLI (`6239a12`)
- Map validated 7z streams to archive files (`022ccf9`)
- Cache immutable journal manifest serialization (`af8ff85`)
- Add conservative 7z stream index prototype (`9d81c57`)
- Revert "Redesign the ZeroExtract download website" (`8d74064`)
- Redesign the ZeroExtract download website (`8138d2d`)
- Migrate ZeroExtract website to Vercel (`9b0b895`)
- Label macOS downloads as an early preview (`125b446`)
- Include solid extraction tests, macOS plist checks, and decoder PATH fix (`12bb32c`)
- Test cross-platform fixes on CI (`1764d36`)
- docs: sync website metadata to v0.3.2 release (`93d3762`)

## [v0.3.2] - 2026-12-06

### Fixed
- The desktop app acknowledges archive drops as a copy operation and opens the archive for review.
- The download page selects the visitor’s desktop platform and supports keyboard navigation between platform tabs.

## [v0.3.1] - 2026-12-06

### Added
- Standalone macOS desktop app with Apple silicon and Intel disk images. Drag ZeroExtract into Applications and open it from Finder.
- Release checks install the app from each disk image and verify its signature, window launch, and archive extraction.

## [v0.3.0] - 2026-12-06

### Added
- macOS CLI and optional desktop app through a Python install. Tested on macOS 15 on Apple silicon and Intel.
- APFS disk space reclamation for uncompressed RAR archive parts, with automated low-space extraction and recovery tests.

### Changed
- macOS extraction checks for filenames that differ only by letter case or equivalent Unicode spellings before changing the archive.
- The website download section includes a macOS setup guide, and the README begins with a quick start.

## [v0.2.2] - 2026-12-05

### Changes
- test(release): make release script tests version-agnostic across bumps (`05069a3`)
- build(release): pin PyInstaller transitive deps and align docs fallback URL check (`8851593`)
- fix(recovery,gui): track external staging ownership, refine pause status, and update icon (`7f50d48`)

## [v0.2.1] - 2026-12-05

### Added
- **Unified Preflight & Budget Inspection (`run_preflight()` / `PreflightShield.inspect()`)**: Shared non-mutating validation and per-filesystem headroom simulation across CLI extraction, CLI `--dry-run`, GUI extraction, GUI dry-run, and the GUI Test button (`run_gui_preflight()`), reporting strategy, verified checks, required/available bytes by filesystem, and the first budget-exceeding point.
- **Crash-Safe RAR4 Store Progressive Reclamation**: Progressive intermediate volume unlinking with journaled `unlink_intent`, dual-slot `.cursor` checkpoints, HMAC-authenticated `.rar-store-journal.json` manifests, `os.fsync` + SHA-256 readback verification before sparse hole-punching, and clean resumption even after `part01` is deleted.
- **Member-Level Multipart ZIP Reclamation**: Verified Central Directory + Local File Header dependency mapping, upfront CRC32 validation, HMAC-authenticated `.zip-multi-journal.json` restart journal (with `publishing` state reconciliation), and progressive volume unlinking (falling back to full source retention on unsafe or data-descriptor `bit 3` layouts).
- **Single-Instance Windows Explorer Launcher (`zeroextract-explorer.exe`)**: User-restricted Windows named-pipe coordinator (current-user SID DACL, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, peer PID/session/SID checks, and mutual HMAC `authkey` challenge-response) coalescing multi-part Explorer selections into one GUI window and one extraction without dropping valid resume requests.
- **PySide6 Desktop UI Upgrade**: Upgraded the desktop GUI (`zeroextract/cli/gui.py`, `[gui]` extra in `pyproject.toml`, bundled in `zeroextract.spec`) to PySide6 with hero drop-zone onboarding, plain-language options, live Free Space / Space Saved / ETA feedback, and an Open Output Folder completion action.

### Changed
- **Conservative External Decoder Retention**: Compressed RAR4, RAR5, and 7z archives retain source volumes and decode via `UnRAR` or `7z` with upfront size/budget checks and atomic `.unpack_part` staging (no `compact /c`).
- **GUI / CLI `Extract Here` Parity**: Fixed GUI `Extract Here` and `--explorer here` to extract directly into the archive's parent directory (`extract_here=True`), matching CLI `--extract-here`.
- **Cross-Platform Hardening**: Guarded Win32 `ctypes`/named-pipe APIs behind `sys.platform == "win32"`, added `manifest_key()` fallbacks when `LOCALAPPDATA` is unset, guarded POSIX `sync_parent()` across read-only ancestor mounts, and kept `zeroextract.exe` console CLI stdout/stderr/exit codes intact.

### Fixed
- Calculate extraction speed and remaining time when an archive decoder only reports byte counts.
- Give queued archives separate default output folders and explain existing-file conflicts when a shared folder is selected.
- Keep Python 3.9 imports compatible and handle long Linux runtime directories in the Explorer launcher.

## [v0.2.0] - 2026-12-05

### Added
- Reverse tail-first ZIP/ZIP64 extraction with lockstep tail truncation and 64 KiB cluster-aligned sparse hole punching (`FSCTL_SET_ZERO_DATA` on NTFS/ReFS, `fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE)` on Linux).
- Desktop Tkinter GUI (`--gui`), `--dry-run`, `--recover` for EOCD-less ZIPs, `--extract-here`, password support, and sidecar transaction journaling.
- GitHub Pages website (`docs/`) with interactive storage simulator, trust strip, and standalone Windows/PyPI release automation.
