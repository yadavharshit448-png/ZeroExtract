"""Safety and transaction subsystem for ZeroExtract.

Provides:
- ChecksumError, CorruptionError, JournalError, CorruptionGuard: Archive integrity and security validation.
- PreflightShield: Zero-byte pre-verification pass ensuring archive integrity before extraction.
- AtomicWriter: Two-phase commit atomic file writing with .unpack_part staging.
- TransactionJournal: Crash-safe transaction journal tracking extraction progress and volume unlinking.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from zeroextract.safety.atomic import AtomicWriter
from zeroextract.safety.exceptions import (
    ChecksumError,
    CorruptionError,
    CorruptionGuard,
    JournalError,
    PathTraversalError,
    SafetyError,
)
from zeroextract.safety.journal import TransactionJournal
from zeroextract.safety.preverify import PreflightShield

if TYPE_CHECKING:
    from zeroextract.app.preflight import (
        BudgetExceedance,
        FilesystemBudget,
        PreflightReport,
        run_preflight,
    )

_COMPAT_PREFLIGHT_EXPORTS = {
    "BudgetExceedance",
    "FilesystemBudget",
    "PreflightReport",
    "run_preflight",
}


def __getattr__(name: str) -> Any:
    if name in _COMPAT_PREFLIGHT_EXPORTS:
        from zeroextract.app import preflight

        return getattr(preflight, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "SafetyError",
    "ChecksumError",
    "CorruptionError",
    "JournalError",
    "PathTraversalError",
    "CorruptionGuard",
    "PreflightShield",
    "PreflightReport",
    "FilesystemBudget",
    "BudgetExceedance",
    "run_preflight",
    "AtomicWriter",
    "TransactionJournal",
]
