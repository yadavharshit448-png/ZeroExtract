<div align="center">

<img src="docs/assets/favicon.svg" alt="ZeroExtract logo" width="64" height="64">

# ZeroExtract

**Unpack massive game downloads and huge folders without needing double the free disk space.**

[![Latest Release](https://img.shields.io/github/v/release/yadavharshit448-png/ZeroExtract?label=Download&color=2563eb)](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/yadavharshit448-png/ZeroExtract/release.yml?branch=main&label=CI)](https://github.com/yadavharshit448-png/ZeroExtract/actions/workflows/release.yml)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-4b5563)](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776ab)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-16a34a)](LICENSE)

[**Download Free App**](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest) · [**Official Website**](https://zeroextract.vercel.app/) · [**How It Works**](#the-double-space-problem) · [**FAQ**](#faq--built-in-safety) · [**For Developers**](#for-developers--power-users)

</div>

---

## The Double-Space Problem

Downloaded a **50 GB game** on a drive with **55 GB free**? Normal apps (WinRAR, 7-Zip, Windows Explorer) fail because they unpack everything *before* you can delete the download — needing **100 GB** of space:

```text
Your Drive: 55 GB free (with a 50 GB game download already sitting on it)

  Standard Extractors:  [ 50 GB download ] + [ 50 GB unpacked game ] = Needs 100 GB -> ERROR: Not enough space!
  ZeroExtract:          Unpacks each file, checks it, and frees old archive space as it goes -> Game ready to play!
```

Instead of forcing you to uninstall games just to make temporary room, ZeroExtract unpacks your files and clears space from finished parts of the archive along the way.

> [!IMPORTANT]
> **Heads-up before you start:** On `.zip` files and uncompressed split downloads (like `.part1.rar` Store or `.z01` / `.zip.001`), ZeroExtract frees space by shrinking or removing finished archive parts as files finish unpacking. **If you want to keep a copy of the original download, back it up to another drive first.**
>
> Compressed `.rar` and `.7z` archives keep your original archive untouched and check whether your drive has enough free space before starting.

---

## Quick Start on Windows

### 1. Download & Open
1. Grab **`zeroextract.exe`** from the [**Latest Release**](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest) (no Python or extra installers required).
2. Double-click `zeroextract.exe` to launch the desktop window.

> [!NOTE]
> **Windows SmartScreen notice:** Because this free open-source build is not commercially code-signed, Windows may show *"Windows protected your PC"* on first run. Click **More info → Run anyway**, or verify the file's SHA-256 checksum on the [official download page](https://zeroextract.vercel.app/#download).

### 2. Unpack Any Archive in 3 Clicks
1. **Drop your archive** (`.zip`, `.rar`, `.7z`, or the first split part like `.part1.rar` / `.z01` / `.zip.001`) onto the window, or click **Open archive**.
2. Choose your destination folder (or click **Extract beside archive**).
3. Use **Compare disk space** to see how much room each mode needs. For ZIP files, select **Keep original archive** if you want to save the download. Click **Check archive** to verify files without changing anything, or click **Extract files** to start.

### 3. Optional: Add to Windows Right-Click Menu
Want to unpack directly from File Explorer?
- From a repository clone or source download, place `zeroextract.exe` and `zeroextract-explorer.exe` inside a `dist\` folder next to **`install_context_menu.bat`** (or run **`build_exe.bat`**) and then run **`install_context_menu.bat`** once to add a cascading **ZeroExtract >** menu when you right-click any archive:
  - **Open with ZeroExtract**
  - **Extract files...**
  - **Extract to archive folder (No Extra Space)**
  - **Extract Here (No Extra Space)**
  - **Test archive (Dry-Run)**
- Or drag and drop any archive file directly onto **`zeroextract.bat`**.
- To remove the right-click menu, run **`uninstall_context_menu.bat`**.

## Quick Start on macOS

> [!WARNING]
> **macOS support is in early preview.** We’ve tested it on macOS 15, and you may run into issues on your Mac. macOS may block the first launch because the app hasn’t been notarized by Apple.

1. Download the disk image for your Mac. Check **Apple menu → About This Mac** if you are unsure whether it has an Apple chip or an Intel processor.

   [Apple silicon (.dmg)](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest/download/ZeroExtract-macOS-arm64.dmg) · [Intel (.dmg)](https://github.com/yadavharshit448-png/ZeroExtract/releases/latest/download/ZeroExtract-macOS-x86_64.dmg)

2. Open the `.dmg`, drag **ZeroExtract** to **Applications**, then open it from Finder. The app bundles Python and the desktop GUI.
3. Open an archive in ZeroExtract or choose **Open With → ZeroExtract** in Finder. Select **Check archive** before extracting. Use an APFS drive to reclaim space inside uncompressed RAR archive parts.

If macOS blocks the first launch, verify that you got the app from the official GitHub release before deciding whether to approve it under **System Settings → Privacy & Security → Open Anyway**. [Apple’s guide to opening downloaded apps](https://support.apple.com/en-us/102445)

<details>
<summary>Install with Python instead</summary>

From a [source checkout](#option-2-install-from-source-python-39) with Python 3.12, run:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[gui]"
python -m zeroextract --gui
```

For a command-line-only setup, install with `python -m pip install -e .` in the virtual environment. Try `python -m zeroextract ~/Downloads/GameArchive.zip --dry-run` to check an archive before extracting. Use an APFS drive to reclaim space inside RAR Store archive parts. Archives with filenames that differ only by letter case or equivalent Unicode spellings are rejected on macOS to prevent files from overwriting each other.

</details>

## Quick Start on Linux

Install Python 3.9 or later, Git, and `pipx` with your package manager. Then run:

```bash
pipx ensurepath
pipx install git+https://github.com/yadavharshit448-png/ZeroExtract.git
```

Open a new terminal if `zeroextract` is unavailable after installation. Check an archive with `zeroextract GameArchive.zip --dry-run`.

If you prefer to install in a Python virtual environment, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install git+https://github.com/yadavharshit448-png/ZeroExtract.git
```

On Debian or Ubuntu, install `python3-venv` if the `venv` command is unavailable. Both install methods keep ZeroExtract in its own Python environment.

---

## What Files Are Supported?

| Archive Type | Space-Saving Behavior | Extra Tools Needed? |
|---|---|---|
| **Single `.zip` / `.zip64`** | Frees space continuously as each file finishes unpacking | None (built in) |
| **Split `.part1.rar` (Store / Uncompressed)** | Frees space inside parts & removes finished slices automatically | None (built in) |
| **Split `.z01` / `.zip.001`** | Removes finished split slices as dependent files complete (when layout allows) | None (built in) |
| **Compressed `.rar` / `.part1.rar` (RAR4 / RAR5)** | Keeps original archive safe; verifies free disk space upfront | [WinRAR / UnRAR](https://www.rarlab.com/rar_add.htm) |
| **`.7z` / `.7z.001`** | Keeps the archive and checks whether the files fit | Built-in for supported independent blocks. Other layouts use [7-Zip](https://www.7-zip.org/) |
| **TAR, TAR.GZ, TAR.BZ2, TAR.XZ** | Keeps the archive and checks whether the files fit | None |
| **Password-protected archives** | Supported across `.zip`, `.rar`, and `.7z` via the **Password** button | Matches format above |

> [!TIP]
> **Why might compressed `.rar` or `.7z` need extra tools?** Standard compressed RAR5 and solid `.7z` streams cannot safely drop finished pieces mid-stream without risking the rest of the archive. ZeroExtract uses UnRAR or 7-Zip safely and checks your exact disk budget before extracting a single file.

---

<a id="corruption--crash-safeguards"></a>
## FAQ & Built-In Safety

<details open>
<summary><strong>Does ZeroExtract delete my original archive?</strong></summary>

For `.zip`, uncompressed split `.rar` (Store), and safe multi-part `.zip` sets, **yes** — freeing finished archive data as files finish extracting is how ZeroExtract avoids needing 2× free space. Always keep a backup on another drive if you want to save the original download. Compressed `.rar` and `.7z` keep the original archive by default.

</details>

<details>
<summary><strong>What if my download is corrupted or I type the wrong password?</strong></summary>

ZeroExtract checks archive headers, file checksums, and passwords **before** writing files or freeing space. If anything is broken or the password is wrong, it stops immediately and leaves your archive untouched.

</details>

<details>
<summary><strong>What if my PC shuts down, battery dies, or I click "Pause and resume later"?</strong></summary>

ZeroExtract saves a small progress file right next to your archive while it works:
- Keep your **extracted output folder**, **remaining archive parts**, and **progress file** together in the same location.
- Reopen the archive in ZeroExtract (or run the same command again) to continue from where it stopped.
- **Important:** Do not delete already-extracted files while paused if earlier archive parts were already cleared — if completed files are missing, ZeroExtract stops safely rather than pretending it can recreate removed parts.

</details>

<details>
<summary><strong>My ZIP download was cut off or damaged earlier — can ZeroExtract fix it?</strong></summary>

Open **Advanced ▾** in the desktop app (or pass `--recover` in the CLI) and turn on **Fix damaged ZIP**. ZeroExtract scans intact entries and verifies checksums in memory before touching disk. *(Encrypted entries and ambiguous layouts are safely rejected.)*

</details>

<details>
<summary><strong>Does ZeroExtract collect data, show ads, or need internet?</strong></summary>

No. ZeroExtract is **100% free and open source (MIT License)**, runs completely offline on your computer, and contains zero telemetry, ads, or accounts.

</details>

### Need Help or Found a Bug?
- **Questions & Downloads:** Visit the [Official Website & FAQ](https://zeroextract.vercel.app/#faq)
- **Bug Reports & Feature Ideas:** Open a [GitHub Issue](https://github.com/yadavharshit448-png/ZeroExtract/issues)
- **Support ZeroExtract:** Star the repository or [Sponsor on GitHub](https://github.com/sponsors/yadavharshit448-png)

---
---

## For Developers & Power Users

Everything below covers Python/CLI installation, command-line flags, internal space-reclamation mechanics, testing, builds, and contributing.

<a id="option-2-install-from-source-python-39"></a>
### Install from Source (Python 3.9+)

The CI matrix covers **Windows**, **Linux**, and **macOS 15** on Apple silicon and Intel with **Python 3.9, 3.12, and 3.13**. Core extraction uses only the Python standard library.

```bash
git clone https://github.com/yadavharshit448-png/ZeroExtract.git
cd ZeroExtract

# Headless CLI only (pure Python stdlib, zero third-party packages)
python -m pip install -e .

# CLI + PySide6 Desktop GUI (--gui)
python -m pip install -e ".[gui]"
```

Run directly from a source checkout without installing:

```bash
python -m zeroextract --help
python -m zeroextract --gui   # requires PySide6-Essentials>=6.7.0 / .[gui]
```

### Command-Line Usage & Options

```bash
# Extract into ./GameArchive/
zeroextract "D:\Downloads\GameArchive.zip"

# Extract to a specific directory
zeroextract "D:\Downloads\GameArchive.part01.rar" -o "D:\Games\GameArchive"

# Simulate preflight, strategy selection, and per-filesystem headroom without mutating anything
zeroextract "D:\Downloads\GameArchive.zip" --dry-run

# Encrypted archive
zeroextract "D:\Downloads\GameArchive.7z" -p "secret" -o "D:\Games\GameArchive"
```

| Flag | Short | Description |
|---|---|---|
| `--output-dir` | `-o` | Target output directory for extracted files |
| `--password` | `-p` | Password for encrypted ZIP, RAR, or 7z archives |
| `--extract-here` | | Extract directly into the archive's parent directory instead of creating a subfolder |
| `--gui` | | Launch the PySide6 desktop GUI |
| `--extract-dialog` | | With `--gui`, open the Choose Where to Extract dialog immediately |
| `--dry-run` | | Run unified preflight + budget simulation without modifying files |
| `--list` | | Show archive contents without changing files |
| `--json` | | Print one JSON array with `--list` or `--dry-run` |
| `--keep-archive` | | Extract without changing the original archive. Single and split ZIPs use free space for all extracted files and do not need a resume file. If stopped, use a new destination to extract again. |
| `--reclaim-7z` | | Beta. Reclaim packed space from supported independent 7z blocks. The archive is changed permanently. Choose an existing destination on the same drive. |
| `--reclaim-rar` | | Beta. Reclaim packed space from supported independent RAR5 members. The archive is changed permanently. Choose an existing destination on the same drive. |
| `--restore-zip` | | Rebuild a verified ZIP containing intact remaining members from a paused ZIP extraction |
| `--no-verify` | | Skip the 0-byte preflight integrity verification pass |
| `--recover` | | Attempt safe Local File Header recovery on EOCD-less ZIPs without a journal |
| `--min-headroom` | | Minimum free disk space cushion in bytes (default: `10485760` / 10 MiB) |
| `--chunk-size` | | Streaming buffer and sparse punch chunk size in bytes (default: `1048576` / 1 MiB) |
| `--quiet` | `-q` | Suppress interactive terminal output |
| `--verbose` | `-v` | Enable detailed diagnostic messages |
| `--version` | | Print version (`zeroextract <version>`) and exit |
| `--help` | `-h` | Show help message and exit |

**Exit codes:** `0` success · `1` runtime/preflight/extraction failure · `2` invalid arguments · `130` interrupted (`Ctrl+C`).

### Architecture & Reclamation Engines

1. **Unified Preflight & Budget Simulation (`zeroextract/app/preflight.py`)**:
   - CLI extraction, `--dry-run`, GUI extraction, GUI dry-run, and GUI Check archive all execute `run_preflight()` (`PreflightShield.inspect()`).
   - Validates headers, CRCs, passwords, output path collisions, and Zip Slip traversal (`PathTraversalError`) without mutating source files, reporting strategy, verified checks, per-filesystem byte budgets, and the first budget-exceeding step.
2. **Single ZIP / ZIP64 Reverse Tail-Truncation (`zeroextract/formats/zip_reverse.py`)**:
   - Extracts members strictly tail-to-head by physical header offset, writing each member to `.unpack_part`, flushing with `os.fsync`, verifying CRC32, promoting via `durable_replace` (`MoveFileExW` / `os.replace`), and truncating the archive tail via Win32 `SetEndOfFile` / POSIX `ftruncate`.
3. **Multipart RAR4 Store (`-m0`) Sparse Punching & Volume Unlinking (`zeroextract/formats/rar_store.py`)**:
   - Verifies member layouts upfront, flushes 16 MiB batches and checks SHA-256 on readback, writes dual-slot `.cursor` checkpoints and authenticated manifests, then punches 64 KiB-aligned sparse holes and journals each volume deletion. See the [filesystem map](map/objects/filesystem-safety/sparse-puncher.md) for the platform-specific calls.
4. **Multipart ZIP Member-Level Reclamation (`zeroextract/formats/multi_volume.py`)**:
   - Maps Central Directory + Local File Header volume spans with upfront CRC32 validation and HMAC-authenticated `.<stem>.zip-multi-journal.json` restart state, unlinking finished slices progressively when layout is safe (falling back to full source retention on unsafe or data-descriptor `bit 3` layouts).
5. **External Decoders for Compressed RAR4/RAR5 & 7z (`zeroextract/formats/rar_sparse.py`, `sevenz_sparse.py`, `external.py`)**:
   - Delegates to `UnRAR` (`unrar`) or `7-Zip` (`7z` / `7zz` / `7za`) with full source retention, upfront space/budget validation, `.unpack_part` staging, and `.<archive>.zeroextract-journal.json` resume state.
6. **`--recover` for EOCD-less ZIPs**:
   - Scans unambiguous Local File Headers and validates CRCs in memory prior to extraction; rejects encrypted entries, `bit 3` data-descriptor layouts, unsupported compression methods, and mid-entry truncations.
7. **Single-Instance Windows Explorer IPC (`zeroextract/cli/explorer.py`)**:
   - `zeroextract-explorer.exe` coalesces multi-file Explorer selections over a current-user SID-restricted Windows named pipe with `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, peer PID/session/SID checks, and mutual HMAC challenge-response.

<details>
<summary><strong>Verification & Automated Test Suite</strong></summary>

```bash
# Unit tests (headless core)
python -m pytest tests/unit

# Behavioral PySide6 GUI tests (offscreen, requires .[gui])
# PowerShell:
$env:QT_QPA_PLATFORM="offscreen"; $env:ZEROEXTRACT_REQUIRE_GUI_TESTS="1"; python -m pytest tests/unit/test_gui.py

# Full 4-tier E2E test suite
python tests/run_e2e_tests.py --tier all
```

Observed results on Windows (Python 3.12):
- **Unit suite (`tests/unit`)**: `269 passed, 6 skipped` (conditional quota/platform skips)
- **Offscreen GUI suite (`test_gui.py`, `test_new_features.py`)**: `20 passed`
- **E2E Tier 1 (Feature Coverage)**: `70 / 70 passed`
- **E2E Tier 2 (Boundary & Corner Cases)**: `73 / 73 passed`
- **E2E Tier 3 (Subsystem Combinations)**: `18 / 18 passed`
- **E2E Tier 4 (Real-World Scenarios)**: `14 / 14 passed`

</details>

<details>
<summary><strong>Building Standalone Binaries, Releasing & PyPI</strong></summary>

**Windows Executables (`zeroextract.exe`, `zeroextract-cli.exe` & `zeroextract-explorer.exe`):**
```cmd
build_exe.bat
```
Or manually with PyInstaller (`pip install -r requirements-release.txt`):
```bash
python -m PyInstaller --clean --noconfirm zeroextract.spec
python -m PyInstaller --clean --noconfirm zeroextract-cli.spec
python tests/smoke_executable.py dist/zeroextract.exe
```

**Automated CI/CD Release:**
```bash
python scripts/release.py 0.4.0 --dry-run
# Or push a release tag (runs cross-platform CI + builds + GitHub Release):
git tag v0.4.0 && git push origin v0.4.0
```

**PyPI Package:**
```bash
pip install build twine
python -m build
twine upload dist/*
```

</details>

### Repository Navigation & Contributing

- **Agent & Architecture Map (ICM)**: Start at [`AGENTS.md`](AGENTS.md) or browse the walkable system map under [`map/AGENTS.md`](map/AGENTS.md).
- **Website Versions Archive**: See [`previews/CONTEXT.md`](previews/CONTEXT.md) for the isolated showcase hub (`classic-live`, `v1`–`v15`; locked baselines: `classic-live`, `v12`, `v14`).
- **Contributing**: See [`CONTRIBUTING.md`](CONTRIBUTING.md) for development setup, cross-platform CI rules, and PR guidelines.
- **Security**: See [`SECURITY.md`](SECURITY.md) for vulnerability reporting and security design guarantees.
- **Changelog & License**: [`CHANGELOG.md`](CHANGELOG.md) · [`LICENSE`](LICENSE) (MIT)

### Beta 7z space reclamation

The command line can reclaim space from a supported non-solid 7z with several independent files. It currently supports flat archives on sparse-capable Windows and Linux filesystems. Choose an existing folder on the same filesystem and use `--reclaim-7z --dry-run` to check the archive and disk budget. Remove `--dry-run` to start. The archive remains on disk, but reclaimed areas can no longer be decoded. To resume after an interruption, run the same command with the same folder. Keep the extracted files, the archive and its recovery record together during the run. A forced stop can leave a partial staging file that still uses disk space. Use keep-archive mode for archives you need to open again.
