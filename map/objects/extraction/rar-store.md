---
type: object
cluster: extraction
universe: live
status: verified
entity: zeroextract/formats/rar_store.py
verified_at: 2026-12-05 (3c99b12)
---

# Multipart RAR4 Store Engine (`zeroextract.formats.rar_store`)

Progressive sparse hole-punching and volume-unlinking extractor for uncompressed (`-m0`) multipart RAR4 archives with crash-safe checkpoints.

## Why this shape

RAR4 Store volumes hold uncompressed member bytes at deterministic offsets across split parts, allowing 64 KiB-aligned sparse hole-punching (`ALIGN = 65536`) and progressive deletion of finished intermediate volumes after `os.fsync` + SHA-256 readback verification.

## Shape

- Batch size `BATCH = 16 MiB`; alignment `ALIGN = 65536`; sidecar suffix `SUFFIX = ".rar-store-journal.json"`.
- Dual-slot `.cursor` checkpoints, HMAC-authenticated manifests, and `unlink_intent` recorded before volume deletion.
- Raises `ExternalDecoderRequired` when compression/solid features require `UnRAR` (`rar_sparse.py`).

Citations: `zeroextract/formats/rar_store.py:27-42`, `zeroextract/formats/rar_store.py:375`

## Connected to

- **owns:** `plan`, `HeadroomEstimate`, `ExternalDecoderRequired`
- **owned-by:** `zeroextract.formats`
- **joins:** [sparse-puncher.md](../filesystem-safety/sparse-puncher.md), [multi-volume.md](multi-volume.md), [preflight-report.md](preflight-report.md)
- **looks-like-but-is-not:** `zeroextract/formats/rar_sparse.py` (external `UnRAR` full-retention extractor)

## If you change this

- **Hits:** `tests/unit/test_store_recovery.py`, `tests/unit/test_rar_multi_volume.py`, `zeroextract/app/inspect.py:85-100`
- **Does not hit:** `zeroextract/formats/sevenz_sparse.py`

## Surfaces

| Surface | Role |
|---|---|
| Multipart RAR4 `-m0` extraction & resume | Reads/writes `.rar-store-journal.json` and `.cursor` |

## See

- Source: `zeroextract/formats/rar_store.py`
