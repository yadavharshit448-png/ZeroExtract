---
type: object
cluster: extraction
universe: live
status: verified
entity: zeroextract/app/preflight.py
verified_at: 2026-12-05 (3c99b12)
---

# Unified Preflight & Inspection (`zeroextract.app`)

Shared non-mutating archive recognizer (`inspect_archive()`) and disk-budget simulator (`run_preflight()` → `PreflightReport`) used identically by CLI, GUI, and `--dry-run`.

## Why this shape

Centralizing format recognition, sidecar resume detection, and per-filesystem disk-budget simulation prevents GUI previews, dry-runs, and real extractions from disagreeing on strategy or required space.

## Shape

- `ArchiveInspection` (`zeroextract/app/inspect.py:28`): `kind`, `volumes`, `entries`, `is_resume`, `journal_path`.
- `PreflightReport` (`zeroextract/app/preflight.py:46`): `ok`, `strategy`, `reclamation_mode`, `required_by_filesystem`, `available_by_filesystem`, `first_over_budget`, `errors`.
- `PreflightShield.inspect()` (`zeroextract/safety/preverify.py:33`) delegates to `run_preflight()`.

Citations: `zeroextract/app/inspect.py:18-69`, `zeroextract/app/preflight.py:18-73`, `zeroextract/app/preflight.py:289`, `zeroextract/safety/preverify.py:33-59`

## Connected to

- **owns:** `run_preflight`, `PreflightReport`, `inspect_archive`
- **owned-by:** `zeroextract.app`
- **joins:** [zip-reverse.md](zip-reverse.md), [rar-store.md](rar-store.md), [multi-volume.md](multi-volume.md), [headroom-monitor.md](../filesystem-safety/headroom-monitor.md)
- **looks-like-but-is-not:** `PreflightShield` (`zeroextract/safety/preverify.py`, compatibility wrapper)

## If you change this

- **Hits:** `tests/unit/test_app_architecture.py`, `zeroextract/cli/main.py`, `zeroextract/cli/gui.py`
- **Does not hit:** OS sparse IOCTLs directly (`zeroextract/fs/sparse.py`)

## Surfaces

| Surface | Role |
|---|---|
| CLI / `--dry-run` / GUI Check archive | Reads `PreflightReport` before any mutation |

## See

- Source: `zeroextract/app/preflight.py`
- Source: `zeroextract/app/inspect.py`
