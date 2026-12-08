# Versioning, Release Inputs & Exclusions

## Version Strings (Must Stay Synchronized)

- `pyproject.toml` (`version = "..."`)
- `setup.py` (`version="..."`)
- `zeroextract/__init__.py` (`__version__ = "..."`)
- `CHANGELOG.md` (`## [vX.Y.Z]`)
- `README.md` (`git tag vX.Y.Z && git push origin vX.Y.Z` — checked literally by `scripts/release.py`)
- `docs/index.html` and `docs/app.js` (release badges, terminal snippet, fallback download URL, SHA-256)

## Release Inputs vs. Local Exclusions

- **Included release inputs**: `zeroextract/`, `scripts/release.py`, `docs/`, `tests/`, `run_zeroextract.py`, `zeroextract.spec`, `zeroextract-cli.spec`, `zeroextract.ico`, `pyproject.toml`, `setup.py`, `requirements-release.txt`, `MANIFEST.in`, `README.md`, `CHANGELOG.md`, `LICENSE`, `.github/workflows/release.yml`.
- **Local-only & package exclusions** (`.gitignore` & `MANIFEST.in`, enforced by `test_app_architecture.py`): `Promo Raw/`, `demo/`, `film/`, `launch-film/`, `previews/` (website archive, tracked in git but pruned from PyPI/Vercel prod), `ship_eating_apple.jpg`, `ZeroExtract_Launch_Film_Plan.md`, `ZeroExtract_Software_Engineering_Review.md`, `ZeroExtract_Cross_Platform_Test_Report.md`, `openscreen-demo-plan.md`, `.agents/`, `skills-lock.json`.

## Release Check

Pushing a tag matching `v*` or running `python scripts/release.py X.Y.Z` triggers `.github/workflows/release.yml` to verify metadata agreement across package files, changelog, docs, and built `.exe` binaries before publishing.
