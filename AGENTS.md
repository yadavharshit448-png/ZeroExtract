# ZeroExtract — Agent & Repository Entry

In-place, zero-extra-space archive extractor (`zeroextract/`, Python `>=3.9`, zero core third-party deps, optional `PySide6-Essentials` GUI).

## Where Things Live

| Path | Purpose |
|---|---|
| [README.md](README.md) | User & gamer guide first; developer/CLI/architecture reference at the bottom |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributor setup, PR checklist, and testing commands |
| [SECURITY.md](SECURITY.md) | Vulnerability reporting and path/IPC security boundaries |
| [map/AGENTS.md](map/AGENTS.md) | **ICM System Map** — nouns, verbs, change-impact index, and colliding names |
| [map/_shared/CONTEXT.md](map/_shared/CONTEXT.md) | Stable project rules (cross-platform CI, release rules, GUI UX, commands) |
| [zeroextract/](zeroextract/__init__.py) | Core package (`app/`, `cli/`, `formats/`, `fs/`, `safety/`) |
| [tests/](tests/run_e2e_tests.py) | Unit suite (`tests/unit/`) and 4-tier E2E suite (`tests/e2e/`) |
| [scripts/release.py](scripts/release.py) | Version bump, metadata verification, PyInstaller smoke & git release helper |
| [docs/index.html](docs/index.html) | Vercel static site (vanilla HTML/CSS/JS — currently V16 Tactile Green Grid) |
| [previews/CONTEXT.md](previews/CONTEXT.md) | Isolated archive of all website versions (`classic-live`, `v1`–`v16`; locked: `classic-live`, `v12`, `v14`, `v16`) |

## Route by Task

| If you are... | Read first | Then check |
|---|---|---|
| Editing extraction, FS, CLI, or GUI code | [map/AGENTS.md](map/AGENTS.md) | [map/effects/CONTEXT.md](map/effects/CONTEXT.md) |
| Changing GUI labels or UX | [map/_shared/gui-ux-rules.md](map/_shared/gui-ux-rules.md) | [map/objects/cli-gui/desktop-gui.md](map/objects/cli-gui/desktop-gui.md) |
| Working on Windows/Linux compatibility | [map/_shared/cross-platform.md](map/_shared/cross-platform.md) | [map/_shared/commands.md](map/_shared/commands.md) |
| Preparing a release or editing metadata | [map/_shared/release-rules.md](map/_shared/release-rules.md) | [map/processes/release-bump-and-verify.md](map/processes/release-bump-and-verify.md) |
| Running tests or building `.exe` | [map/_shared/commands.md](map/_shared/commands.md) | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Core Invariants

1. Keep core `dependencies = []` in `pyproject.toml`; never import `PySide6` or `zeroextract.cli.gui` on headless CLI startup.
2. Keep user-facing README/GUI copy plain-language and jargon-free; reserve internal terms for developer sections.
3. Verify ICM map links after doc edits: `python -I map/_tools/links.py map`.
