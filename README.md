# ZeroExtract 🚀

**Zero-Extra-Space In-Place Archive Extractor for Large Games & Datasets**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-306%20Automated-brightgreen.svg)]()
[![Platform: Windows & Linux](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)]()

[Website & Direct Downloads](https://yadavharshit448-png.github.io/ZeroExtract/) &bull; [GitHub Releases](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest) &bull; [Sponsor / Commercial Inquiry](https://yadavharshit448-png.github.io/ZeroExtract/#support)

---

## 🎮 The Problem: The "Double Space" Dilemma

When you download a **50 GB game archive** from the internet and have **55 GB of free disk space**, traditional extraction software (WinRAR, 7-Zip, Windows Explorer, unar) fails:

```
[Available Disk Space: 55 GB]
1. Download 50 GB game archive:      [■■■■■■■■■■] (50 GB used, 5 GB free)
2. Try extracting the game:          ❌ ERROR: Not enough disk space!
                                      Extraction requires an additional 50 GB.
                                      Total needed: 100 GB.
```

Standard extractors unpack all files to disk first before you can delete the original archive, requiring **2× the archive size** (100 GB). If you don't have that extra space, you simply cannot play the game.

---

## 💡 The Solution: ZeroExtract

**ZeroExtract** minimizes extra space needed by matching the safest reclamation strategy to each archive format:

- **Single ZIP / ZIP64**: Unpacks entries tail-to-head and **truncates the archive tail** after each file is fsynced, CRC32-verified, and durably committed (`SetEndOfFile` / `ftruncate`), cutting peak overhead down to the largest remaining member.
- **Multipart RAR4 Store (`-m0`)**: Punches 64 KiB-aligned sparse holes (`FSCTL_SET_ZERO_DATA` / `fallocate`) and unlinks finished volume parts progressively using dual-slot `.cursor` checkpoints.
- **Multipart ZIP (`.z01`/`.zip`, `.zip.001`)**: Maps Central Directory dependencies upfront and unlinks finished split slices progressively when safe.
- **Compressed RAR4 / RAR5 & 7z**: Retains the original archive intact and validates total required output space upfront via external `UnRAR` or `7z` decoders.

```
[Available Disk Space: 55 GB — Single ZIP / Multipart Split Example]
1. Download 50 GB ZIP/split archive: [■■■■■■■■■■] (50 GB used, 5 GB free)
2. Run ZeroExtract:
   - Commit Game_Asset_03 (5 GB)     -> Tail truncated / slice unlinked (5 GB reclaimed)
   - Commit Game_Asset_02 (10 GB)    -> Tail truncated / slice unlinked (10 GB reclaimed)
   - ...
3. Finish: Game is fully playable, original reclaimed parts gone.
```

---

## ⚙️ How It Works (Technical Architecture)

ZeroExtract utilizes a multi-layered filesystem and compression pipeline:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        ZeroExtract CLI Engine                          │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
           ┌────────────────────────┴────────────────────────┐
           ▼                                                 ▼
┌───────────────────────────────┐         ┌───────────────────────────────┐
│     Preflight Shield (F8)     │         │   Transaction Journal (F10)   │
│ 0-byte non-destructive scan   │         │ 2-phase commit state tracking │
│ Checks CRCs & headers first   │         │ Crash recovery & resumption   │
└──────────────┬────────────────┘         └──────────────┬────────────────┘
               │                                         │
               ▼                                         ▼
┌────────────────────────────────────────────────────────────────────────┐
│                         Decompression Pipeline                         │
├───────────────────────────────────┬────────────────────────────────────┤
│ Reverse Tail Truncation (F2, F5)  │ Multi-Volume Stream Deletion (F3)  │
│ Unpacks entries tail-to-head,     │ Unlinks .z01, .part1.rar, .001     │
│ physically truncates archive file │ slices immediately upon completion │
├───────────────────────────────────┴────────────────────────────────────┤
│ Chunked Sparse Deallocation (F1, F7)                                   │
│ Win32 FSCTL_SET_ZERO_DATA / FSCTL_SET_SPARSE 64KB hole punching        │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    Two-Phase Commit Atomic Writer (F9)                 │
│ Writes to .unpack_part -> Verifies CRC32 -> os.replace atomic rename   │
│ Zero partial, broken, or corrupt files left on disk if interrupted     │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Unified Preflight & `--dry-run`**: CLI extraction, CLI `--dry-run`, GUI extraction, GUI dry-run, and the GUI Test button all route through `run_preflight()` (`PreflightShield.inspect()`). It validates headers, CRCs, passwords, and destination collisions without mutating any archive, then reports the selected strategy, what was verified, per-filesystem required/available bytes, and the first budget-exceeding point.
2. **Reverse Tail-First Truncation (ZIP / ZIP64)**: Single ZIP/ZIP64 archives are extracted in **reverse order (tail-to-head)** with physical tail truncation after every member is written to `.unpack_part`, flushed with `os.fsync`, CRC32-verified, and durably committed to disk.
3. **Multipart RAR4 Store (`-m0`) Progressive Reclamation**: Multi-volume RAR4 Store sets are verified upfront and extracted in batches with `os.fsync`, SHA-256 readback verification, dual-slot `.cursor` checkpoints, HMAC-authenticated `.rar-store-journal.json` manifests, 64 KiB sparse hole-punching, and progressive intermediate volume unlinking (journaled via `unlink_intent` before deletion so crashes resume cleanly even after `part01` is gone).
4. **Multipart ZIP Member-Level Reclamation**: Split ZIP sets (`.z01`/`.zip`, `.zip.001`) build a verified Central Directory + Local File Header dependency map with upfront CRC32 validation and an HMAC-authenticated `.zip-multi-journal.json` restart journal, unlinking consumed volumes progressively as dependent members are fsynced and atomically published (falling back to full source retention for unsafe/bit-3 layouts).
5. **Conservative External Decoders (Compressed RAR / RAR5 / 7z)**: Compressed RAR4, RAR5, and 7z archives use `UnRAR` or `7z` with full source retention (no `compact /c`), upfront size/budget verification, and atomic `.unpack_part` staging.
6. **Crash-Safe 2-Phase Commit & Atomic Staging**: Output files are written to `.unpack_part`, flushed with `os.fsync`, and atomically promoted via `durable_replace` (`MoveFileExW` / `os.replace`). Sidecar journals (`.<archive>.zeroextract-journal.json`, `.rar-store-journal.json`, `.zip-multi-journal.json`) are removed automatically on 100% completion.

---

## 📥 Download & Installation

### Option 1: Windows Standalone App (Recommended — No Python Needed)
1. Download the latest **`zeroextract.exe`** from the [**GitHub Releases**](https://github.com/yadavharshit448-png/zeroextract/releases) page.
2. Double-click or run `zeroextract.exe --gui` for the desktop interface, or extract directly from terminal:
   ```cmd
   zeroextract.exe "D:\Downloads\GameArchive.zip"
   ```
3. *(Optional)* Run **`install_context_menu.bat`** to install `zeroextract.exe` and `zeroextract-explorer.exe` into `%LOCALAPPDATA%\Programs\ZeroExtract\` and add the cascading **"ZeroExtract >"** Windows Explorer right-click menu (*Open*, *Extract files...*, *Extract to archive folder*, *Extract Here*, and *Test archive (Dry-Run)*) with single-instance coalescing for multi-part selections.

### Option 2: Install from Source (Python 3.9+)
Tested on Python 3.9, 3.12, and 3.13 across Windows and Linux. Clone or download this repository, then choose either the dependency-free CLI install or the desktop GUI install:

- **CLI only (pure Python stdlib, zero third-party dependencies):**
  ```bash
  git clone https://github.com/yadavharshit448-png/ZeroExtract.git
  cd ZeroExtract
  python -m pip install -e .
  ```
- **CLI + PySide6 Desktop GUI (`--gui`):**
  ```bash
  python -m pip install -e ".[gui]"
  ```

### Option 3: Portable / No Installation Needed
Run the CLI directly from a source checkout:
```bash
python -m zeroextract --help
```
To launch the desktop GUI without an editable install, install the `[gui]` extra (or `PySide6-Essentials>=6.7.0`) first, then run:
```bash
python -m zeroextract --gui
```

### Optional External Decoder Prerequisites (Compressed RAR / RAR5 & 7z)
- **Single ZIP, ZIP64, Multipart ZIP, and Multipart RAR4 Store (`-m0`)** work out of the box with zero external tools.
- **Compressed RAR4 / RAR5 (`.rar`, `.part1.rar`)** require `UnRAR`: install [WinRAR / UnRAR](https://www.rarlab.com/rar_add.htm) (`C:\Program Files\WinRAR\UnRAR.exe` on Windows, or `unrar` on `PATH` via e.g. `apt install unrar` / `winget`). If missing, ZeroExtract stops before extracting with `No RAR extraction tool found. Please ensure WinRAR / UnRAR is installed.`
- **7z Archives (`.7z`, `.7z.001`)** require 7-Zip: install [7-Zip](https://www.7-zip.org/) (`C:\Program Files\7-Zip\7z.exe` on Windows, or `7z` / `7zz` / `7za` on `PATH` via `p7zip-full` / `7zip`). If missing, ZeroExtract stops before extracting with `No 7-Zip extraction tool found. Please ensure 7-Zip (7z/7zz/7za) is installed.`

---

## 🚀 Usage

### 1. Basic Extraction
Extract an archive directly into a folder next to it:
```bash
zeroextract "D:\Downloads\CyberpunkGame.zip"
```

### 2. Custom Output Directory
Specify where the extracted game should be placed:
```bash
zeroextract "D:\Downloads\EldenRing.zip" -o "D:\Games\EldenRing"
```

### 3. Drag-and-Drop (Windows Explorer)
Simply drag your game archive (`.zip`, `.zip.001`, `.part1.rar`, `.z01`) directly onto `zeroextract.bat` in Windows Explorer!

### 4. Dry-Run Simulation
Inspect an archive, calculate uncompressed payload size, and verify disk space savings without writing anything:
```bash
zeroextract "D:\Downloads\GameArchive.zip" --dry-run
```

### 5. Multi-Part Split Archives
Provide either the first part or the main `.zip` file — ZeroExtract automatically discovers all companion parts in sequence:
```bash
zeroextract "D:\Downloads\BigGame.part1.rar" -o "D:\Games\BigGame"
# or
zeroextract "D:\Downloads\BigGame.zip.001" -o "D:\Games\BigGame"
# or
zeroextract "D:\Downloads\BigGame.zip" -o "D:\Games\BigGame"
```

---

## 🛠️ Command-Line Options

| Flag | Short | Description |
|---|---|---|
| `--output-dir` | `-o` | Destination directory for extracted game files |
| `--extract-here` | | Extract directly into the archive's parent directory instead of creating a subfolder |
| `--gui` | | Launch the interactive desktop Graphical User Interface |
| `--extract-dialog` | | With `--gui`, open the Extraction Path and Options dialog immediately |
| `--dry-run` | | Simulate extraction without modifying files or shrinking archive |
| `--no-verify` | | Skip 0-byte preflight verification (start extracting immediately) |
| `--recover` | | Attempt safe Local File Header recovery on EOCD-less ZIPs without a journal |
| `--min-headroom` | | Minimum free disk space cushion in bytes (default: `10485760` / 10 MB) |
| `--chunk-size` | | I/O streaming buffer and sparse cluster chunk size (default: `1048576` / 1 MB) |
| `--quiet` | `-q` | Suppress interactive progress bar (ideal for scripts/batch) |
| `--verbose` | `-v` | Output detailed diagnostics |
| `--version` | | Display ZeroExtract version |
| `--help` | `-h` | Display usage and help message |

---

## 🛡️ Corruption & Crash Safeguards

| Failure Mode | How ZeroExtract Protects Your Data |
|---|---|
| **Corrupted Download / Bad CRC** | Preflight Shield validates member CRCs before extraction. Aborts with 0 bytes extracted and 0 bytes truncated from archive. |
| **Power Cut / Cancel Midway** | Keep the remaining archive parts, extracted output folder, and resume journal together to resume. Journals live beside the archive by default (`.<archive>.zeroextract-journal.json` for single ZIP, external RAR, and external 7z; `.<base>.rar-store-journal.json` + `.cursor` for multipart RAR4 Store; `.<base>.zip-multi-journal.json` for multipart ZIP; legacy `.unpack_journal.json` inside the output folder is also recognized). Because ZIP/multipart extraction reclaims already-completed parts in place, if earlier completed outputs are missing or altered after their archive bytes were removed, normal resume stops safely and preserves the remaining archive and journal—restore the missing files from backup before resuming. |
| **Missing EOCD / Lost Journal** | If an unjournaled ZIP lost its EOCD after a partial extraction (while remaining entries are intact), pass `--recover` to validate remaining Local File Headers and CRCs in memory before resuming extraction. *Limitations:* `--recover` requires unambiguous entry boundaries and rejects encrypted entries, data-descriptor (`bit 3`) layouts, unsupported compression methods, and mid-entry truncations without modifying the archive. |
| **Aborted Mid-File** | Active files are written to `.unpack_part`. On abort, `.unpack_part` is cleaned up so no broken files are left in the game folder. |
| **Low Disk Headroom** | Headroom monitor checks free space continuously. If free disk space drops below `--min-headroom`, extraction safely pauses/aborts before disk fills. |
| **Malicious Zip Slip** | Path traversal attacks (`../../evil.dll`) are sanitized and rejected with `PathTraversalError`. |

---

## 🧪 Comprehensive Verification Suite

ZeroExtract includes an extensive unit and 4-tier E2E test suite (306 automated tests):

```bash
# Run all unit tests
python -m pytest tests/unit

# Run full 4-tier E2E test suite (feature coverage, boundary cases, combinations, real-world)
python tests/run_e2e_tests.py --tier all
```

**Test Coverage Results:**
- **Unit Tests**: 131 Passed, 1 conditional skip (`test_real_quota`, requires `ZEROEXTRACT_QUOTA_ROOT` or privileged Windows mount)
- **Tier 1 (Feature Coverage F1–F14)**: 70 / 70 Passed (100%)
- **Tier 2 (Boundary & Corner Cases)**: 73 / 73 Passed (100%)
- **Tier 3 (Subsystem Combinations)**: 18 / 18 Passed (100%)
- **Tier 4 (Real-World Scenarios)**: 14 / 14 Passed (100%)
- **Total**: **306 Passed** (1 conditional quota skip on unprivileged Windows)

---

## 📦 Deployment & Distribution

### 1. Standalone Windows Executables (`zeroextract.exe` & `zeroextract-explorer.exe`)
Build both the console CLI executable and the windowless Explorer launcher via `zeroextract.spec`, smoke-test, and install into `%LOCALAPPDATA%\Programs\ZeroExtract\`:
```cmd
build_exe.bat
```
The built binaries will be in `dist\zeroextract.exe` and `dist\zeroextract-explorer.exe`.

### 2. Windows Explorer Right-Click Integration
Double-click `install_context_menu.bat` to install the binaries and register the cascading **"ZeroExtract >"** Windows Explorer right-click menu (using the single-instance `zeroextract-explorer.exe` named-pipe coordinator). To remove it later, run `uninstall_context_menu.bat`.

### 3. GitHub Releases (Automated CI/CD)
The repository includes `.github/workflows/release.yml`. Pushing a tag (`git tag v0.2.1 && git push origin v0.2.1`) automatically triggers GitHub Actions to run all tests across Windows and Ubuntu, build `zeroextract.exe` and `zeroextract-explorer.exe`, build wheels, and publish a complete GitHub Release.

### 4. PyPI Deployment
To publish to the Python Package Index so anyone can run `pip install zeroextract`:
```bash
pip install build twine
python -m build
twine upload dist/*
```

---

## 📄 License

MIT License. Free for personal and commercial use.
