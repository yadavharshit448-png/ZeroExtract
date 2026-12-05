---
type: process
status: verified
consumes: [../objects/extraction/zip-reverse.md, ../objects/extraction/rar-store.md, ../objects/extraction/multi-volume.md]
produces: [../objects/filesystem-safety/reverse-truncator.md, ../objects/filesystem-safety/sparse-puncher.md, ../objects/filesystem-safety/transaction-journal.md]
verified_at: 2026-12-05 (3c99b12)
---

# sparse-reclaim-and-unlink

Reclaims physical disk blocks in-place only after extracted outputs are flushed, verified, and durably committed to disk.

## Input → Movement → Output

Verified extracted payloads are written to `.unpack_part` and flushed with `os.fsync`. After CRC32 or SHA-256 readback checks pass and outputs are atomically renamed via `durable_replace`, the source archive is truncated from the tail, sparse-punched in 64 KiB ranges, or unlinked volume-by-volume with journaled `unlink_intent`.

## Why this shape

If source archive blocks were freed before destination data was durably committed, a power loss would destroy both source and output; ordering verify → durable rename → journal → reclaim preserves crash recoverability.

## Steps

1. Stage output to `.unpack_part`, flush, verify checksum, and atomically rename (`zeroextract/safety/journal.py:22`).
2. Record completion in sidecar journal / dual-slot `.cursor` (`zeroextract/formats/rar_store.py:30`, `zeroextract/formats/multi_volume.py:42-43`).
3. Reclaim source bytes: tail-truncate single ZIP (`zeroextract/fs/truncator.py:108`), sparse-punch 64 KiB clusters (`zeroextract/fs/sparse.py:186`), or unlink completed slices after `unlink_intent`.

## If you change this

- **Hits:** `zeroextract/fs/sparse.py`, `zeroextract/fs/truncator.py`, `zeroextract/safety/journal.py`, `tests/e2e/test_tier1_features.py`
- **Does not hit:** `zeroextract/cli/explorer.py`

## Surfaces

| Surface | Role |
|---|---|
| Single ZIP, Multipart ZIP, RAR4 Store | Frees space continuously without 2× overhead |

## See

- Objects: [sparse-puncher.md](../objects/filesystem-safety/sparse-puncher.md), [reverse-truncator.md](../objects/filesystem-safety/reverse-truncator.md), [transaction-journal.md](../objects/filesystem-safety/transaction-journal.md)
- Source: `zeroextract/fs/sparse.py`
