# ZeroExtract System Map

Walkable ICM System Map for the ZeroExtract codebase. Read this before editing code so you know what each noun is, how processes move, and what else breaks if you change one.

## Map Catalog

| Path | What it answers |
|---|---|
| [CONTEXT.md](CONTEXT.md) | How to walk this map, universe tags (`live`/`leftover`/`ghost`), verification |
| [_shared/CONTEXT.md](_shared/CONTEXT.md) | Stable factory rules: cross-platform CI, release rules, GUI UX, commands |
| [_meta/schema.md](_meta/schema.md) | Closed node types (`object`, `process`) and frontmatter schema |
| [objects/CONTEXT.md](objects/CONTEXT.md) | Nouns clustered by layer (`cli-gui/`, `extraction/`, `filesystem-safety/`) |
| [processes/CONTEXT.md](processes/CONTEXT.md) | End-to-end movements (`preflight-and-extract`, `sparse-reclaim-and-unlink`, `release-bump-and-verify`) |
| [effects/CONTEXT.md](effects/CONTEXT.md) | **Change-impact index**: "If I touch X, which cards must I open?" |

## Product Copy vs. Code Name Collisions

User-facing GUI labels intentionally avoid internal terminology. Use this table to translate:

| User / GUI Copy | Code / CLI Equivalent | Owning File |
|---|---|---|
| "Keep original archive" | archive-preserving extraction via `--keep-archive` |
| "Compare disk space" | shared preflight for both extraction modes |
| "Check archive" | `run_gui_preflight()` / `PreflightShield.inspect()` | `zeroextract/cli/gui.py` |
| "Test without changing files" | `--dry-run` (`run_preflight()`) | `zeroextract/app/preflight.py` |
| "Fix damaged ZIP" | `--recover` (EOCD-less LFH scan) | `zeroextract/formats/zip_reverse.py` |
| "Verify files before extracting" | `!no_verify` (0-byte CRC32 pass) | `zeroextract/app/preflight.py` |
| "Extract beside archive" | `--extract-here` (`extract_here=True`) | `zeroextract/cli/main.py` |
| "Pause and resume later" | Sidecar journal + `.cursor` checkpoint | `zeroextract/safety/journal.py` |
