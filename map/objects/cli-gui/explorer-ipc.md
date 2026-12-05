---
type: object
cluster: cli-gui
universe: live
status: verified
entity: zeroextract/cli/explorer.py
verified_at: 2026-12-05 (3c99b12)
---

# Windows Explorer IPC (`zeroextract.cli.explorer`)

Single-instance coordinator (`zeroextract-explorer.exe`) that coalesces Windows Explorer context-menu selections into one GUI window over an authenticated named pipe.

## Why this shape

Right-clicking a multi-part archive selection in Explorer invokes the shell command once per selected file; forwarding over a user-SID-restricted named pipe prevents duplicate extractions and race conditions.

## Shape

- Allowed actions: `ACTIONS = {"open", "dialog", "folder", "here", "test"}`.
- Security boundaries: current-user SID DACL, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, peer PID/session/SID checks, and mutual HMAC `authkey` challenge-response.
- The shared launcher uses authenticated Unix sockets on POSIX. macOS uses a short, private socket directory under `/tmp` when the default path exceeds Darwin's socket path limit.

Citations: `zeroextract/cli/explorer.py:27-38`, `zeroextract/cli/explorer.py:43-100`, `zeroextract/cli/explorer.py:406`

## Connected to

- **owns:** `launch`, `ACTIONS`
- **owned-by:** `run_zeroextract.py:37-62`
- **joins:** [desktop-gui.md](desktop-gui.md)
- **looks-like-but-is-not:** `zeroextract/cli/windows_setup.py` (path normalization helper)

## If you change this

- **Hits:** `install_context_menu.bat:42-65`, `run_zeroextract.py`, `SECURITY.md`, `tests/unit/test_new_features.py`
- **Does not hit:** Linux CLI execution (`sys.platform == "win32"` guarded)

## Surfaces

| Surface | Role |
|---|---|
| Windows Explorer `ZeroExtract >` submenu | Launches `zeroextract-explorer.exe --explorer <action> "%1"` |

## See

- Source: `zeroextract/cli/explorer.py`
