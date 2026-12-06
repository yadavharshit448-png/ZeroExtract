# Setup, Test & Build Commands

Run all commands from the repository root.

## Install

```bash
# Headless CLI (pure Python stdlib, zero third-party deps)
python -m pip install pytest setuptools wheel
python -m pip install -e .

# With optional PySide6 desktop GUI
python -m pip install -e ".[gui]"
```

## Verify

```bash
# Unit tests
python -m pytest tests/unit

# Behavioral GUI tests (offscreen, requires .[gui])
# PowerShell:
$env:QT_QPA_PLATFORM="offscreen"; $env:ZEROEXTRACT_REQUIRE_GUI_TESTS="1"; python -m pytest tests/unit/test_gui.py

# 4-tier E2E suite (matches CI)
python tests/run_e2e_tests.py --tier all

# Headless CLI import isolation
python -c "import zeroextract.cli.main, sys; assert 'zeroextract.cli.gui' not in sys.modules and 'PySide6' not in sys.modules"
```

## Build Standalone Windows Executables

```bash
python -m PyInstaller --clean --noconfirm zeroextract.spec
python tests/smoke_executable.py dist/zeroextract.exe
```

Outputs `dist/zeroextract.exe` (console CLI) and `dist/zeroextract-explorer.exe` (windowless Explorer launcher).

## Build the Standalone macOS App

Run from macOS with the Python release dependencies installed:

```bash
python -m pip install -r requirements-release.txt
bash scripts/macos/package.sh
```

Outputs `dist/ZeroExtract.app` and a `.dmg` for the build machine's architecture. CI builds Apple silicon (`arm64`) and Intel (`x86_64`) images separately, installs each app from the image, and verifies the bundle signature, version, window launch, and ZIP/RAR smoke extraction.
