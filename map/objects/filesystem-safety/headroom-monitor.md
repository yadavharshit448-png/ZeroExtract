---
type: object
cluster: filesystem-safety
universe: live
status: verified
entity: zeroextract/fs/headroom.py
verified_at: 2026-12-05 (3c99b12)
---

# Headroom Monitor (`HeadroomMonitor`)

Continuously queries free disk space via Win32 `GetDiskFreeSpaceExW` or POSIX `shutil.disk_usage` to enforce the `--min-headroom` safety cushion before and during extraction.

## Why this shape

Extracting on near-full SSDs risks OS instability if free space hits zero; walking up to the nearest existing ancestor directory lets preflight check headroom even when `--output-dir` does not exist yet.

## Shape

- Raises `LowHeadroomError` carrying `path`, `free_bytes`, `required_bytes`, `cushion_bytes`, `shortage_bytes`.
- Default cushion: `10 * 1024 * 1024` (10 MiB).

Citations: `zeroextract/fs/headroom.py:17-64`

## Connected to

- **owns:** `HeadroomMonitor`, `LowHeadroomError`
- **owned-by:** `zeroextract.fs`
- **joins:** [preflight-report.md](../extraction/preflight-report.md), [multi-volume.md](../extraction/multi-volume.md)
- **looks-like-but-is-not:** `HeadroomEstimate` (`zeroextract/formats/rar_store.py:42`, per-step simulation int subclass)

## If you change this

- **Hits:** `tests/unit/test_fs.py`, `zeroextract/app/preflight.py`, `zeroextract/cli/gui.py`
- **Does not hit:** `zeroextract/cli/explorer.py`

## Surfaces

| Surface | Role |
|---|---|
| Preflight & runtime extraction loops | Blocks or aborts cleanly before disk fills |

## See

- Source: `zeroextract/fs/headroom.py`
