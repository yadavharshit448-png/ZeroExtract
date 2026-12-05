---
type: object
cluster: filesystem-safety
universe: live
status: verified
entity: zeroextract/fs/truncator.py
verified_at: 2026-12-05 (3c99b12)
---

# Reverse Tail Truncator (`ReverseTruncator`)

Shrinks archive files from tail to head using Win32 `SetFilePointerEx` + `SetEndOfFile` or POSIX `f.truncate()`, returning trailing disk blocks to the OS immediately.

## Why this shape

Tail truncation works on every standard filesystem even when sparse hole punching is unsupported, making single-ZIP reverse extraction universally reliable.

## Shape

- Guards Win32 `kernel32` bindings behind `sys.platform == "win32"`.
- Raises `TruncateError` (`OSError`) with optional `win_error` code on failure.

Citations: `zeroextract/fs/truncator.py:32-42`, `zeroextract/fs/truncator.py:108`

## Connected to

- **owns:** `ReverseTruncator`, `TruncateError`
- **owned-by:** `zeroextract.fs`
- **joins:** [zip-reverse.md](../extraction/zip-reverse.md)
- **looks-like-but-is-not:** [sparse-puncher.md](sparse-puncher.md)

## If you change this

- **Hits:** `tests/unit/test_fs.py`, `zeroextract/formats/zip_reverse.py`
- **Does not hit:** `zeroextract/formats/rar_store.py`

## Surfaces

| Surface | Role |
|---|---|
| `ZipReverseExtractor` | Shrinks `.zip`/`.zip64` after each durably committed member |

## See

- Source: `zeroextract/fs/truncator.py`
