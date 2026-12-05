# AGENTS.md — ZeroExtract Coding Agent Guide

Guide for AI coding agents working in the **ZeroExtract** repository.

## Project Overview

ZeroExtract is an in-place, zero-extra-space archive extractor for **Windows** (NTFS/ReFS sparse files + file truncation) and **Linux** (`fallocate(FALLOC_FL_PUNCH_HOLE | FALLOC_FL_KEEP_SIZE)` + file truncation).

- **Python**: `>=3.9` (CI runs on Python `3.12` across `windows-latest` and `ubuntu-latest`)
- **Core Runtime Dependencies**: None (`dependencies = []` in `pyproject.toml`). Keep the core package pure Python stdlib + `ctypes` OS bindings.
- **License**: MIT (`LICENSE`)

---

## Repository Layout

```text
zeroextract/
  __init__.py               # Package version (__version__)
  __main__.py               # `python -m zeroextract` entrypoint
  cli/
    main.py                 # CLI parser, extraction orchestration, exit codes (0/1/2/130)
    gui.py                  # Tkinter desktop GUI (--gui)
    ui.py                   # TerminalUI progress & formatting
    windows_setup.py        # Windows path normalization & Explorer context menu helpers
  formats/
    zip_reverse.py          # ZipReverseExtractor (reverse-order extraction + tail truncation)
    chunked_sparse.py       # Shared chunked sparse hole-punching extraction helpers
    rar_sparse.py           # RarSparseExtractor (RAR sparse extraction)
    sevenz_sparse.py        # SevenZSparseExtractor (.7z sparse extraction)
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
    exceptions.py           # Custom exception hierarchy
tests/
  unit/                     # Fast unit tests (`pytest tests/unit`)
  e2e/                      # Tier 1–4 end-to-end tests
  fixtures/                 # archive_builder.py & test harness
  run_e2e_tests.py          # Custom E2E test runner (`--tier all`)
docs/
  index.html                # GitHub Pages site (vanilla HTML/CSS/JS)
  styles.css
  app.js
  assets/favicon.svg
.github/workflows/
  release.yml               # CI (Ubuntu + Windows tests, PyInstaller .exe, PyPI wheel, GitHub Release)
```

---

## Setup & Test Commands

Install in editable mode with `pytest`:

```bash
pip install pytest setuptools wheel
pip install -e .
```

Run unit tests:

```bash
python -m pytest tests/unit
```

Run E2E test suite (matches CI):

```bash
python tests/run_e2e_tests.py --tier all
```

Build standalone Windows executable locally (requires PyInstaller):

```bash
pyinstaller --onefile --icon zeroextract.ico --name zeroextract --clean run_zeroextract.py
```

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

## Versioning & Releases

Version strings live in:
- `pyproject.toml` (`version = "..."`)
- `setup.py` (`version="..."`)
- `zeroextract/__init__.py` (`__version__ = "..."`)
- `docs/index.html` and `docs/app.js` (display version strings)

Pushing a tag matching `v*` (e.g. `git tag -a v0.2.0 -m "Release v0.2.0" && git push origin main v0.2.0`) triggers `.github/workflows/release.yml` to run all tests, build `dist/zeroextract.exe` and the Python wheel/sdist, and publish a GitHub Release automatically.

---

## Desktop UI & UX Guidelines (Gamers & Non-Tech Users)

When modifying or redesigning the desktop GUI (`zeroextract/cli/gui.py` or a new frontend), enforce these user-experience invariants:

1. **Plain-Language Copy (Zero Jargon by Default)**:
   - Never expose raw CLI flags or internal terms like `EOCD-less ZIP (--recover)`, `0-Byte Preflight`, or `sidecar journal` as primary labels.
   - Use plain-English equivalents (e.g., *"Verify files before extracting"*, *"Fix damaged ZIP"*, *"Test without changing files"*), with technical details tucked into tooltips or an *"Advanced"* expander.
2. **Make In-Place Archive Modification Unmistakable**:
   - Because ZeroExtract shrinks/truncates and deletes consumed multi-volume parts in place, warn first-time or non-tech users clearly *before* extraction starts (e.g., *"Original archive parts will be freed as files extract — keep a backup if needed"*).
3. **Hero Drop Zone & Visible Drag-and-Drop**:
   - Never show a blank white table on launch. Display a clear centered drop zone / quick-start card (*"Drop .zip, .rar, or .7z here or click Open"*), and gracefully indicate when `tkinterdnd2` is unavailable instead of silently disabling drag-and-drop.
4. **Actionable Completion & Gamer-Friendly Feedback**:
   - On completion, offer an **"Open Output Folder"** button directly in the completion state/dialog instead of a plain OK-only `messagebox`.
   - Keep **Free Space**, **Space Saved**, and **ETA** prominent during large multi-part extractions.
