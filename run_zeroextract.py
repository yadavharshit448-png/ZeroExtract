#!/usr/bin/env python3
"""Workspace launcher script for ZeroExtract."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Sequence

from zeroextract.cli.main import main


def _detach_standalone_windows_console() -> bool:
    """Detach from the new console created for an Explorer double-click."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32")
    processes = (wintypes.DWORD * 2)()
    count = kernel32.GetConsoleProcessList(processes, len(processes))
    # A one-file PyInstaller build keeps its parent bootloader in the console.
    parent_pid = os.getppid()
    if count == 2 and set(processes) == {os.getpid(), parent_pid}:
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel32.QueryFullProcessImageNameW.argtypes = (
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
        )
        parent = kernel32.OpenProcess(0x1000, False, parent_pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if parent:
            try:
                path = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(path))
                if kernel32.QueryFullProcessImageNameW(parent, 0, path, ctypes.byref(size)):
                    if Path(path.value) == Path(sys.executable):
                        count = 1
            finally:
                kernel32.CloseHandle(parent)
    if count == 1:
        kernel32.FreeConsole()
        return True
    return False


def _is_desktop_binary() -> bool:
    """Open the GUI when launched from a desktop bundle without arguments."""
    executable = Path(sys.executable)
    if executable.stem.lower() == "zeroextract-explorer":
        return True
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            return executable.parent.name == "MacOS"
        if sys.platform == "win32" and executable.stem.lower() == "zeroextract":
            return _detach_standalone_windows_console()
    return sys.stdout is None and sys.stderr is None


def _write_err(message: str) -> None:
    if sys.stderr is not None:
        try:
            sys.stderr.write(message)
            sys.stderr.flush()
        except OSError:
            pass


def dispatch(argv: Sequence[str] | None = None) -> int:
    """Dispatches CLI or Windows Explorer invocations cleanly."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        if _is_desktop_binary():
            return main(["--gui"])
        return main([])

    if args[0] == "--explorer":
        from zeroextract.cli.explorer import ACTIONS, launch

        if len(args) < 3:
            _write_err(
                "zeroextract: error: --explorer requires an action "
                f"({', '.join(sorted(ACTIONS))}) and at least one archive path.\n"
            )
            return 2

        action = args[1]
        paths = [p for p in args[2:] if p and p.strip()]
        if action not in ACTIONS or not paths:
            _write_err(
                f"zeroextract: error: invalid --explorer arguments (action={action!r}).\n"
            )
            return 2

        try:
            return int(launch(action, paths))
        except ValueError as exc:
            _write_err(f"zeroextract: error: {exc}\n")
            return 2
        except Exception as exc:
            _write_err(f"zeroextract: error: {exc}\n")
            return 1

    return main(args)


if __name__ == "__main__":
    sys.exit(dispatch())
