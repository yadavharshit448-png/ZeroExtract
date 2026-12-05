---
type: process
status: verified
consumes: [../objects/cli-gui/cli-main.md, ../objects/cli-gui/desktop-gui.md, ../objects/extraction/preflight-report.md]
produces: [../objects/extraction/zip-reverse.md, ../objects/extraction/rar-store.md, ../objects/extraction/multi-volume.md]
verified_at: 2026-12-05 (3c99b12)
---

# preflight-and-extract

Validates headers, CRCs, passwords, and per-filesystem disk budgets non-destructively before dispatching to the format-matched extractor.

## Input → Movement → Output

User supplies an archive path via CLI, GUI, or Explorer IPC. `run_preflight()` inspects the archive without mutating files and builds a `PreflightReport` with strategy and disk budgets. If `ok` and not `--dry-run`, the caller dispatches to the matched extractor while tracking progress in a sidecar journal.

## Why this shape

Checking CRCs, passwords, collisions, and headroom before writing a single byte guarantees corrupt downloads abort with zero archive bytes lost.

## Steps

1. Parse CLI args (`zeroextract/cli/main.py:575`) or receive GUI/Explorer trigger (`zeroextract/cli/gui.py:67`, `zeroextract/cli/explorer.py:406`).
2. Inspect and simulate budgets via `run_preflight()` (`zeroextract/app/preflight.py:289`) using `inspect_archive()` (`zeroextract/app/inspect.py:64`) and `HeadroomMonitor` (`zeroextract/fs/headroom.py:64`).
3. Abort with exit `1` (or GUI warning) if `PreflightReport.ok` is false; otherwise run the selected extractor (`zip_reverse`, `rar_store`, `multi_volume`, or external decoder).

## If you change this

- **Hits:** `zeroextract/app/preflight.py`, `zeroextract/cli/main.py`, `zeroextract/cli/gui.py`, `tests/unit/test_app_architecture.py`
- **Does not hit:** `scripts/release.py`

## Surfaces

| Surface | Role |
|---|---|
| CLI & GUI extraction / Check archive / `--dry-run` | All share `run_preflight()` |

## See

- Objects: [cli-main.md](../objects/cli-gui/cli-main.md), [preflight-report.md](../objects/extraction/preflight-report.md), [zip-reverse.md](../objects/extraction/zip-reverse.md)
- Source: `zeroextract/app/preflight.py`
