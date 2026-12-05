---
type: object
cluster: filesystem-safety
universe: live
status: verified
entity: zeroextract/safety/journal.py
verified_at: 2026-12-05 (3c99b12)
---

# Crash-Safe Transaction Journal (`TransactionJournal`)

Maintains atomic sidecar progress journals and durable file promotion (`durable_replace`, `sync_parent`) so interrupted extractions resume cleanly without corrupting outputs.

## Why this shape

In-place reclamation deletes or truncates source bytes permanently; atomic `.unpack_part` staging + `os.fsync` + `durable_replace` + journaled progress ensure crashes never leave half-written destination files or lose track of reclaimed entries.

## Shape

- `sync_file()` uses `F_FULLFSYNC` on macOS for regular output and journal files before the caller can reclaim source bytes. Other platforms use `os.fsync`.
- `sync_parent()` fsyncs parent directories on POSIX and stops at read-only mount boundaries.
- Sidecars: `.<archive>.zeroextract-journal.json` (single ZIP / external decoders), `.<stem>.rar-store-journal.json` + `.cursor`, `.<stem>.zip-multi-journal.json` (legacy `.unpack_journal.json` in output dir is `leftover` compat).

Citations: `zeroextract/safety/journal.py:22-60`, `zeroextract/safety/journal.py:79-104`

## Connected to

- **owns:** `TransactionJournal`, `JournalState`, `durable_replace`, `sync_file`, `sync_parent`
- **owned-by:** `zeroextract.safety`
- **joins:** [zip-reverse.md](../extraction/zip-reverse.md), [rar-store.md](../extraction/rar-store.md), [multi-volume.md](../extraction/multi-volume.md)
- **looks-like-but-is-not:** `zeroextract/safety/atomic.py` (`AtomicWriter` helper)

## If you change this

- **Hits:** `tests/unit/test_safety.py`, `tests/unit/test_store_recovery.py`, `zeroextract/cli/gui.py:117`
- **Does not hit:** `zeroextract/fs/headroom.py`

## Surfaces

| Surface | Role |
|---|---|
| Resume & crash recovery | Persists completed members and unlinked volumes |

## See

- Source: `zeroextract/safety/journal.py`
