# Contributing to ZeroExtract

Thank you for helping improve ZeroExtract! Whether you are fixing a bug, improving plain-language UX for gamers, or strengthening filesystem safety, this guide gets you started quickly.

## Quick Setup

ZeroExtract targets **Python 3.9+** with **zero third-party runtime dependencies** for the core CLI.

```bash
git clone https://github.com/yadavharshit448-png/ZeroExtract.git
cd ZeroExtract

# Core CLI + test runner
python -m pip install pytest setuptools wheel
python -m pip install -e .

# Optional: include the PySide6 desktop GUI
python -m pip install -e ".[gui]"
```

## Running Tests Before Submitting

Pull requests to `main` run across **Windows**, **Ubuntu Linux**, and **macOS 15** on Apple silicon and Intel (Python 3.9, 3.12, and 3.13), plus offscreen PySide6 GUI tests:

```bash
# 1. Unit tests
python -m pytest tests/unit

# 2. Full 4-tier E2E suite
python tests/run_e2e_tests.py --tier all

# 3. Headless CLI import isolation check (must not import PySide6)
python -c "import zeroextract.cli.main, sys; assert 'zeroextract.cli.gui' not in sys.modules and 'PySide6' not in sys.modules"
```

To run the PySide6 GUI tests headlessly:

```powershell
# PowerShell
$env:QT_QPA_PLATFORM="offscreen"; $env:ZEROEXTRACT_REQUIRE_GUI_TESTS="1"; python -m pytest tests/unit/test_gui.py
```

```bash
# Linux / macOS
QT_QPA_PLATFORM=offscreen ZEROEXTRACT_REQUIRE_GUI_TESTS=1 python -m pytest tests/unit/test_gui.py
```

## Key Engineering & UX Guidelines

Before editing code, read [`AGENTS.md`](AGENTS.md) and the relevant rules under [`map/_shared/`](map/_shared/CONTEXT.md):

1. **Zero Core Runtime Dependencies**: Keep `dependencies = []` in `pyproject.toml`. Use Python stdlib and `ctypes` OS bindings only in core modules; keep `PySide6` isolated to `zeroextract/cli/gui.py`.
2. **Cross-Platform CI**: Guard `kernel32` / `advapi32` / `ctypes.get_last_error()` behind `sys.platform == "win32"`, avoid hardcoded Windows drive letters in cross-platform tests, and copy archive fixtures to a temporary directory before running in-place mutations.
3. **Plain-Language Desktop UX**: Keep user-facing labels in `zeroextract/cli/gui.py` jargon-free for non-technical users and gamers; keep technical details inside tooltips or the **Advanced** expander.
4. **Release Exclusions**: Never stage local demo/media folders (`Promo Raw/`, `demo/`, `film/`, `launch-film/`, etc.) or break release metadata alignment checked by `scripts/release.py`. Website iterations in `previews/` are excluded from PyPI builds (`MANIFEST.in` `prune previews`) and Vercel production deploys (`.vercelignore`).

## Pull Request Checklist

- [ ] Tests pass locally (`pytest tests/unit` and `python tests/run_e2e_tests.py --tier all`)
- [ ] Headless CLI import isolation check passes
- [ ] ICM links pass (`python -I map/_tools/links.py map` and `python -I map/_tools/links.py previews`)
- [ ] User-facing copy stays clear and jargon-free
- [ ] Documentation / [`CHANGELOG.md`](CHANGELOG.md) or [`map/`](map/AGENTS.md) updated if architecture or behavior changed
