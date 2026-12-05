# AGENTS.md — ZeroExtract Coding Agent Guide

Guide for AI coding agents working in the **ZeroExtract** repository.

## Project Overview

ZeroExtract is an in-place, zero-extra-space archive extractor for **Windows** (NTFS/ReFS sparse files + file truncation) and **Linux** (`fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE)` + file truncation).

- **Python**: `>=3.9` (CI tests Python `3.9`, `3.12`, and `3.13` headless across `windows-latest` and `ubuntu-latest`, plus offscreen PySide6 GUI tests on Python `3.12`)
- **Core Runtime Dependencies**: None (`dependencies = []` in `pyproject.toml`). Keep the core package pure Python stdlib + `ctypes` OS bindings.
- **Optional GUI Extra**: `zeroextract[gui]` installs `PySide6-Essentials>=6.7.0` (`pyproject.toml`). Keep headless CLI imports free of `zeroextract.cli.gui` and `PySide6`.
- **License**: MIT (`LICENSE`)

---

## Repository Layout

```text
zeroextract/
  __init__.py               # Package version (__version__)
  __main__.py               # `python -m zeroextract` entrypoint
  app/
    inspect.py              # Shared read-only archive/sidecar recognition & normalized entries
    preflight.py            # Application preflight orchestration & disk-budget simulation
  cli/
    main.py                 # CLI parser, extraction orchestration, exit codes (0/1/2/130)
    gui.py                  # PySide6 desktop GUI (--gui)
    explorer.py             # Single-instance Windows Explorer launcher & named-pipe IPC
    ui.py                   # TerminalUI progress & formatting
    windows_setup.py        # Windows path normalization & Explorer context menu helpers
  formats/
    zip_reverse.py          # ZipReverseExtractor (reverse-order extraction + tail truncation)
    chunked_sparse.py       # Shared chunked sparse hole-punching extraction helpers
    rar_store.py            # Multipart RAR4 Store (-m0) verified sparse + volume-unlink engine
    rar_sparse.py           # RarSparseExtractor (RAR listing & retained-source extraction)
    sevenz_sparse.py        # SevenZSparseExtractor (7z listing & retained-source extraction)
    external.py             # Shared external-decoder stream runner & resume verification
    multi_volume.py         # MultiVolumeStreamer (multi-part split volume streaming & cleanup)
  fs/
    sparse.py               # Win32 DeviceIoControl sparse IOCTLs & Linux fallocate hole punching
    truncator.py            # Safe file tail truncation
    headroom.py             # HeadroomMonitor (disk space cushion checks)
    volume_cleaner.py       # Consumed multi-volume part deletion
  safety/
    preverify.py            # PreflightShield (0-byte CRC32/integrity verification pass)
    journal.py              # TransactionJournal (crash-recovery state)
    atomic.py               # AtomicWriter (safe file writes)
    exceptions.py           # Custom exception hierarchy (including JournalError)
scripts/
  release.py                # Release bump, metadata validation, build, smoke, and git helper
tests/
  unit/                     # Fast unit tests (`pytest tests/unit`)
  e2e/                      # Tier 1–4 end-to-end tests
  fixtures/                 # archive_builder.py & test harness
  run_e2e_tests.py          # Custom E2E test runner (`--tier all`)
  smoke_executable.py       # Standalone executable smoke verification
docs/
  index.html                # GitHub Pages site (vanilla HTML/CSS/JS)
  styles.css
  app.js
  assets/favicon.svg
.github/workflows/
  release.yml               # CI (multi-Python headless tests, offscreen GUI tests, release builds)
```

---

## Setup & Test Commands

Install headless CLI (pure stdlib, no GUI dependencies):

```bash
python -m pip install pytest setuptools wheel
python -m pip install -e .
```

Install with optional PySide6 desktop GUI:

```bash
python -m pip install -e ".[gui]"
```

Run unit tests:

```bash
python -m pytest tests/unit
```

Run behavioral GUI tests headlessly (requires `[gui]` extra):

```bash
# PowerShell:
$env:QT_QPA_PLATFORM="offscreen"; $env:ZEROEXTRACT_REQUIRE_GUI_TESTS="1"; python -m pytest tests/unit/test_gui.py
```

Run E2E test suite (matches CI):

```bash
python tests/run_e2e_tests.py --tier all
```

Build standalone Windows executables locally (requires PyInstaller and `[gui]` extra, or `-r requirements-release.txt`):

```bash
python -m PyInstaller --clean --noconfirm zeroextract.spec
python tests/smoke_executable.py dist/zeroextract.exe
```

This builds both `dist/zeroextract.exe` (console CLI) and `dist/zeroextract-explorer.exe` (windowless Explorer launcher).

---

## Cross-Platform Rules (Critical for CI)

CI runs every push and PR on **both** `windows-latest` and `ubuntu-latest`. Keep these invariants intact:

1. **Guard Windows-only APIs with `sys.platform == "win32"`**:
   - `ctypes.WinDLL("kernel32", ...)` and `ctypes.get_last_error()` do not exist on Linux. Use `getattr(ctypes, "get_last_error", None)` or platform guards.
   - `normalize_windows_path()` converts `/` to `\`; never run it on POSIX paths.
2. **Path & Headroom Checks**:
   - When checking disk headroom for a target `--output-dir` that does not exist yet, walk up to the nearest existing ancestor directory before calling disk space APIs.
3. **Tests Must Be Portable**:
   - Do not hardcode Windows drive letters (e.g. `Z:\...`) in tests that run on Linux—branch on `sys.platform == "win32"` when testing non-existent root/drive paths.
   - Never modify existing archive fixtures in-place without copying to a temporary directory first, since ZeroExtract mutates/truncates/punches holes in source archives.

---

## Website (`docs/`)

- Hosted via **GitHub Pages** from `main` branch `/docs` folder.
- Pure static vanilla HTML/CSS/JS with zero build steps or external CDN dependencies.
- Keep version references (`vX.Y.Z`) and release links aligned with GitHub Releases.

---

## Versioning, Release Inputs, & Exclusions

Version strings live in:
- `pyproject.toml` (`version = "..."`)
- `setup.py` (`version="..."`)
- `zeroextract/__init__.py` (`__version__ = "..."`)
- `CHANGELOG.md` (`## [vX.Y.Z]`)
- `README.md` (release tag snippet)
- `docs/index.html` and `docs/app.js` (display version strings & live release sync)

Product release inputs belong to: `zeroextract/`, `scripts/release.py`, `docs/`, `tests/`, `run_zeroextract.py`, `zeroextract.spec`, `zeroextract.ico`, `pyproject.toml`, `setup.py`, `requirements-release.txt`, `MANIFEST.in`, `README.md`, `CHANGELOG.md`, `LICENSE`, and `.github/workflows/release.yml`. Local film/demo/raw-media directories (`Promo Raw/`, `demo/`, `film/`, `launch-film/`, `ship_eating_apple.jpg`, etc.) are excluded in `.gitignore` and `MANIFEST.in` and must never be staged or bundled into release archives.

Pushing a tag matching `v*` (or running `python scripts/release.py X.Y.Z`) triggers `.github/workflows/release.yml` to validate metadata agreement across package files, changelog, and built executables before publishing a GitHub Release.

---

## Desktop UI & UX Guidelines (Gamers & Non-Tech Users)

When modifying or redesigning the PySide6 desktop GUI (`zeroextract/cli/gui.py`), enforce these user-experience invariants:

1. **Plain-Language Copy (Zero Jargon by Default)**:
   - Never expose raw CLI flags or internal terms like `EOCD-less ZIP (--recover)`, `0-Byte Preflight`, or `sidecar journal` as primary labels.
   - Use plain-English equivalents (e.g., *"Verify files before extracting"*, *"Fix damaged ZIP"*, *"Test without changing files"*), with technical details tucked into tooltips or an *"Advanced"* expander.
2. **Make In-Place Archive Modification Unmistakable**:
   - Because ZeroExtract shrinks/truncates and deletes consumed multi-volume parts in place, warn first-time or non-tech users clearly *before* extraction starts (e.g., *"Original archive parts will be freed as files extract — keep a backup if needed"*).
3. **Hero Drop Zone & Visible Drag-and-Drop**:
   - Never show a blank white table on launch. Display a clear centered drop zone / quick-start card (*"Drop .zip, .rar, or .7z here or click Open"*), with PySide6 drag-and-drop (`QDragEnterEvent` / `QDropEvent`) and an obvious **Open** file-picker button.
4. **Actionable Completion & Gamer-Friendly Feedback**:
   - On completion, offer an **"Open Output Folder"** button directly in the completion state/dialog instead of a plain OK-only `messagebox`.
   - Keep **Free Space**, **Space Saved**, and **ETA** prominent during large multi-part extractions.
