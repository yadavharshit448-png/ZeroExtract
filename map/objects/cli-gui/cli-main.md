---
type: object
cluster: cli-gui
universe: live
status: verified
entity: zeroextract/cli/main.py
verified_at: 2026-12-05 (3c99b12)
---

# CLI Entrypoint (`zeroextract.cli.main`)

Parses command-line flags, launches `--gui` lazily when requested, and dispatches single or multi-archive extraction.

## Why this shape

Separating argument parsing and headless execution from `gui.py` ensures `zeroextract` runs in minimal Linux/container environments with zero third-party packages and zero PySide6 import overhead.

## Shape

- Parser (`create_parser()`): `-o/--output-dir`, `-p/--password`, `--dry-run`, `--list`, `--restore-zip`, `--json`, `--keep-archive`, `--reclaim-7z`, `--reclaim-rar`, `--no-verify`, `--recover`, `--chunk-size`, `--min-headroom`, `--extract-here`, `--gui`, `--extract-dialog`, `-q/--quiet`, `-v/--verbose`, `--version`.
- Exit codes: `0` success, `1` runtime/preflight failure, `2` CLI usage error, `130` interrupted (`KeyboardInterrupt`).

Citations: `zeroextract/cli/main.py:27-119`, `zeroextract/cli/main.py:191`, `zeroextract/cli/main.py:575-646`

## Connected to

- **owns:** `create_parser`, `extract_single_archive`, `main`
- **owned-by:** `run_zeroextract.py:10`, `zeroextract/__main__.py`
- **joins:** [preflight-report.md](../extraction/preflight-report.md), [desktop-gui.md](desktop-gui.md)
- **looks-like-but-is-not:** `run_zeroextract.py` (which adds `--explorer` routing for frozen binaries)

## If you change this

- **Hits:** `run_zeroextract.py`, `tests/unit/test_cli.py`, `tests/unit/test_app_architecture.py` (headless import isolation), `README.md` CLI options table
- **Does not hit:** `zeroextract/fs/sparse.py` OS IOCTL bindings

## Surfaces

| Surface | Role |
|---|---|
| `zeroextract` console script | Primary CLI entrypoint |
| `tests/smoke_executable.py` | Verifies `--version`, `--help`, and exit codes |

## See

- Source: `zeroextract/cli/main.py`
