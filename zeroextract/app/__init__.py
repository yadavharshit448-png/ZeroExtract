"""Application-layer orchestration and shared read-only archive inspection for ZeroExtract."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from zeroextract.app.inspect import ArchiveEntry, ArchiveInspection, inspect_archive
    from zeroextract.app.preflight import (
        BudgetExceedance,
        FilesystemBudget,
        PreflightReport,
        run_preflight,
    )

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "ArchiveEntry": ("zeroextract.app.inspect", "ArchiveEntry"),
    "ArchiveInspection": ("zeroextract.app.inspect", "ArchiveInspection"),
    "inspect_archive": ("zeroextract.app.inspect", "inspect_archive"),
    "BudgetExceedance": ("zeroextract.app.preflight", "BudgetExceedance"),
    "FilesystemBudget": ("zeroextract.app.preflight", "FilesystemBudget"),
    "PreflightReport": ("zeroextract.app.preflight", "PreflightReport"),
    "run_preflight": ("zeroextract.app.preflight", "run_preflight"),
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


__all__ = [
    "ArchiveEntry",
    "ArchiveInspection",
    "inspect_archive",
    "BudgetExceedance",
    "FilesystemBudget",
    "PreflightReport",
    "run_preflight",
]
