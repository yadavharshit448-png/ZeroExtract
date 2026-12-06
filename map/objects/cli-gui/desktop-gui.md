---
type: object
cluster: cli-gui
universe: live
status: verified
entity: zeroextract/cli/gui.py
verified_at: 2026-12-05 (3c99b12)
---

# Desktop GUI (`zeroextract.cli.gui`)

Optional PySide6 desktop window (`--gui`) providing drag-and-drop onboarding, plain-language options, live disk metrics, and pause/resume controls.

## Why this shape

PySide6 is gated behind `try/except ImportError` (`HAS_PYSIDE6`) and optional `[gui]` extra so headless installations stay pure stdlib while Windows standalone users get a native GUI.

## Shape

- Three stacked pages: Hero drop zone (page 0), Archive workspace (page 1), Progress/Outcome (page 2).
- Plain-language controls mapped via [map/AGENTS.md](../../AGENTS.md): `Check archive` → `run_gui_preflight()`, `Test without changing files` → `--dry-run`, `Fix damaged ZIP` → `--recover`.

Citations: `zeroextract/cli/gui.py:19-48`, `zeroextract/cli/gui.py:67-88`, `zeroextract/cli/gui.py:1040-1043`, `zeroextract/cli/gui.py:2306`

## Connected to

- **owns:** `launch_gui`, `run_gui_preflight`, `_explorer_set_key`
- **owned-by:** `zeroextract.cli.main` (lazy import on `--gui`)
- **joins:** [explorer-ipc.md](explorer-ipc.md), [preflight-report.md](../extraction/preflight-report.md)
- **looks-like-but-is-not:** `zeroextract/cli/ui.py` (terminal progress formatter)

## If you change this

- **Hits:** `tests/unit/test_gui.py`, `tests/unit/test_new_features.py`, `map/_shared/gui-ux-rules.md`
- **Does not hit:** Headless CLI extraction (`test_headless_imports_do_not_load_gui_or_unrelated_formats`)

## Surfaces

| Surface | Role |
|---|---|
| `zeroextract --gui` / `zeroextract-explorer.exe` | Interactive desktop interface |
| `ZeroExtract.app` | Same desktop interface in a standalone macOS bundle. See the [build commands](../../_shared/commands.md#build-the-standalone-macos-app). |
| CI `test-gui` job | Runs offscreen Qt behavioral tests |

## See

- Source: `zeroextract/cli/gui.py`
