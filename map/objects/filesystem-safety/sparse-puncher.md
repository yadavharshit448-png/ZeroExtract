---
type: object
cluster: filesystem-safety
universe: live
status: verified
entity: zeroextract/fs/sparse.py
verified_at: 2026-12-05 (3c99b12)
---

# Sparse Hole Puncher (`SparsePuncher`)

Cross-platform sparse file deallocator for Windows, Linux, and macOS.

## Why this shape

Middle-of-file bytes inside multi-part or streamed archives cannot be tail-truncated until the end of the file is reached; punching 64 KiB-aligned sparse holes frees physical filesystem clusters immediately without shifting file offsets.

## Shape

- Win32 IOCTLs: `FSCTL_SET_SPARSE = 0x000900C4`, `FSCTL_SET_ZERO_DATA = 0x000980C8`, `FSCTL_QUERY_ALLOCATED_RANGES = 0x000940CF`.
- Linux `fallocate`: `FALLOC_FL_KEEP_SIZE = 0x01`, `FALLOC_FL_PUNCH_HOLE = 0x02`.
- macOS `F_PUNCHHOLE` lives in `zeroextract/fs/_macos.py`. `SparsePuncher` checks a disposable file on the same volume for both physical block reclamation and `SEEK_DATA` / `SEEK_HOLE` support before budgeting sparse savings.

Citations: `zeroextract/fs/sparse.py:19-26`, `zeroextract/fs/sparse.py:44-62`, `zeroextract/fs/sparse.py:186`

## Connected to

- **owns:** `SparsePuncher`, `SparseError`, `FILE_ZERO_DATA_INFORMATION`
- **owned-by:** `zeroextract.fs`
- **joins:** [rar-store.md](../extraction/rar-store.md), [reverse-truncator.md](reverse-truncator.md)
- **looks-like-but-is-not:** [reverse-truncator.md](reverse-truncator.md) (which shrinks EOF rather than punching interior ranges)

## If you change this

- **Hits:** `tests/unit/test_fs.py`, `tests/unit/test_store_recovery.py`, [cross-platform CI rules](../../_shared/cross-platform.md)
- **Does not hit:** `zeroextract/cli/gui.py`

## Surfaces

| Surface | Role |
|---|---|
| `SparsePuncher` callers | Punches physical disk holes in active archive files |

## See

- Source: `zeroextract/fs/sparse.py`
