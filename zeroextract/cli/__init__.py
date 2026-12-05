"""ZeroExtract Command-Line Interface subsystem (lazy exports for headless imports)."""

from __future__ import annotations

import importlib
from typing import Any

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "launch_gui": ("zeroextract.cli.gui", "launch_gui"),
    "create_parser": ("zeroextract.cli.main", "create_parser"),
    "main": ("zeroextract.cli.main", "main"),
    "TerminalUI": ("zeroextract.cli.ui", "TerminalUI"),
    "create_batch_launcher": ("zeroextract.cli.windows_setup", "create_batch_launcher"),
    "normalize_windows_path": ("zeroextract.cli.windows_setup", "normalize_windows_path"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = target
    mod = importlib.import_module(mod_name)
    value = getattr(mod, attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted([*globals().keys(), *_LAZY_EXPORTS.keys()])


__all__ = [
    "main",
    "create_parser",
    "launch_gui",
    "TerminalUI",
    "normalize_windows_path",
    "create_batch_launcher",
]
