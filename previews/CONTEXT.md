---
type: catalog
status: active
live_version: v16
locked_versions: [classic-live, v12, v14, v16]
---

# Website Versions Archive (Isolated from Live `docs/`)

Isolated archive holding all redesign iterations (`v1`–`v16`) plus the outgoing classic live site (`classic-live`). Kept completely separate from `docs/` (Vercel production `outputDirectory`), `.vercelignore` (`!/docs/`), and Python packages (`MANIFEST.in` `prune previews`).

## Inputs

- Reference: [../AGENTS.md](../AGENTS.md)
- Reference: [../map/_shared/release-rules.md](../map/_shared/release-rules.md)
- Reference: [assets/favicon.svg](assets/favicon.svg)
- Reference: [assets/zeroextract-demo.mp4](assets/zeroextract-demo.mp4)
- Reference: [assets/zeroextract-demo-poster.jpg](assets/zeroextract-demo-poster.jpg)

## Locked Golden Versions

These three folders are **locked** (`status: locked`). Never overwrite, refactor, or delete them:

| Version | Role | Contract |
|---|---|---|
| `classic-live/` | Outgoing `v0.4.0` Geist Light production snapshot | [classic-live/CONTEXT.md](classic-live/CONTEXT.md) |
| `v12/` | Antigravity Studio edition (White + Typewriter + Film + Plushy) | [v12/CONTEXT.md](v12/CONTEXT.md) |
| `v14/` | Daylight Atelier edition (Golden baseline before V16) | [v14/CONTEXT.md](v14/CONTEXT.md) |
| `v16/` | Tactile Green Grid edition (**Active live site in `docs/`**) | [v16/CONTEXT.md](v16/CONTEXT.md) |

## All Stored Versions (`_index.md` + `v1`–`v16`)

- Showcase hub: [index.html](index.html)
- Locked index: [_index.md](_index.md)
- Active live site: [v16/CONTEXT.md](v16/CONTEXT.md) (Tactile Green Grid: Voxel Grass, Pixels, Minecraft Grass, Lego Pieces + Web Audio & Download ASMR grid)
- Experimental iterations: `v1/` through `v11/`, `v13/`, `v15/` (read-only historical snapshots)

## Process: Switching Live `docs/` to a Locked Version

1. Never edit the locked snapshot in `previews/<version>/`.
2. Copy the chosen version's `index.html`, `styles.css`, `app.js`, and needed `assets/` into `../docs/`, rewriting `../assets/` paths to `./assets/`.
3. Preserve `scripts/release.py` and `tests/unit/test_release_script.py` hooks in `docs/index.html` and `docs/app.js` (`badge-new`, `download-exe-btn`, `release-sha256`, `syncLatestRelease`, `[data-dl-tab]`/`[data-dl-panel]`).

## Check

- `python -I map/_tools/links.py previews` exits `0` with `0 broken`
- `python scripts/release.py --verify-metadata` exits `0`
- `python -m pytest tests/unit/test_release_script.py tests/unit/test_app_architecture.py` passes
