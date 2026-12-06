#!/usr/bin/env python3
"""Workspace launcher script for ZeroExtract."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Sequence

from zeroextract.cli.main import main


def _is_desktop_binary() -> bool:
    """Open the GUI when launched from a desktop bundle without arguments."""
    executable = Path(sys.executable)
    if executable.stem.lower() == "zeroextract-explorer":
        return True
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        return executable.parent.name == "MacOS"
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
