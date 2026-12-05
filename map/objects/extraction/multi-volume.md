---
type: object
cluster: extraction
universe: live
status: verified
entity: zeroextract/formats/multi_volume.py
verified_at: 2026-12-05 (3c99b12)
---

# Multi-Volume Streamer (`MultiVolumeStreamer`)

Discovers split archive sequences (`.z01`/`.zip`, `.zip.001`, `.part01.rar`, `.r00`, `.7z.001`), streams across volume boundaries, and coordinates progressive slice deletion.

## Why this shape

Split archives vary in numbering schemes and dependency spans; centralizing sequence parsing, `MultiVolumeStreamReader`, and Central Directory volume-span mapping keeps split ZIP and RAR volume deletion consistent and resumable.

## Shape

- `ZIP_JOURNAL_SUFFIX = ".zip-multi-journal.json"`, `RAR_STORE_JOURNAL_SUFFIX = ".rar-store-journal.json"`.
- Builds verified CD + LFH dependency maps for multipart ZIPs and falls back to source retention on unsafe or `bit 3` data-descriptor layouts.

Citations: `zeroextract/formats/multi_volume.py:42-66`, `zeroextract/formats/multi_volume.py:205`

## Connected to

- **owns:** `MultiVolumeStreamer`, `MultiVolumeStreamReader`, `VolumeInfo`
- **owned-by:** `zeroextract.formats`
- **joins:** [rar-store.md](rar-store.md), [preflight-report.md](preflight-report.md), [headroom-monitor.md](../filesystem-safety/headroom-monitor.md)
- **looks-like-but-is-not:** `zeroextract/formats/external.py` (single external-decoder stream runner)

## If you change this

- **Hits:** `tests/unit/test_app_architecture.py`, `tests/unit/test_rar_multi_volume.py`, `zeroextract/cli/gui.py:56-62`
- **Does not hit:** `zeroextract/fs/truncator.py`

## Surfaces

| Surface | Role |
|---|---|
| Split `.z01`, `.zip.001`, `.part1.rar`, `.7z.001` | Volume discovery, streaming, and cleanup |

## See

- Source: `zeroextract/formats/multi_volume.py`
