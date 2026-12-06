# Changelog

All notable changes to ZeroExtract are documented in this file.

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
