---
type: process
status: verified
consumes: [../objects/cli-gui/cli-main.md, ../objects/cli-gui/desktop-gui.md]
produces: [../objects/cli-gui/explorer-ipc.md]
verified_at: 2026-12-05 (3c99b12)
---

# release-bump-and-verify

Synchronizes semantic versions across package metadata, README, docs, and changelog, then verifies binaries and publishes via GitHub Actions.

## Input → Movement → Output

Developer supplies `X.Y.Z` to `scripts/release.py` (or pushes tag `vX.Y.Z`). Metadata files, `README.md`, `CHANGELOG.md`, and `docs/index.html` are updated or validated together; CI runs cross-platform headless + offscreen GUI tests, builds `zeroextract.exe` and `zeroextract-explorer.exe`, verifies `zeroextract --version` and wheel/sdist contents, and creates the GitHub Release.

## Why this shape

Version drift between `pyproject.toml`, `README.md`, `docs/index.html`, and built executables breaks automated download links and SHA-256 verification on the static site.

## Steps

1. Bump or verify version references via `update_version_files()` / `verify_release_metadata()` (`scripts/release.py:44-169`).
2. Run cross-platform `test` and `test-gui` jobs (`.github/workflows/release.yml:80-160`).
3. Build Windows executables (`zeroextract.spec`), macOS disk images (`scripts/macos/package.sh`), and Python wheel/sdist. Verify the packaged apps and publish the release.

## If you change this

- **Hits:** `scripts/release.py`, `tests/unit/test_release_script.py`, `README.md`, `docs/index.html`, `.github/workflows/release.yml`
- **Does not hit:** Archive extraction algorithms in `zeroextract/formats/`

## Surfaces

| Surface | Role |
|---|---|
| `scripts/release.py` & `.github/workflows/release.yml` | Gates every tagged release |

## See

- Rules: [release-rules.md](../_shared/release-rules.md)
- Source: `scripts/release.py`
