"""Archive formats and in-place extraction engine subsystem for ZeroExtract (lazy exports)."""

from __future__ import annotations

import importlib
from typing import Any

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "ChunkedSparseExtractor": ("zeroextract.formats.chunked_sparse", "ChunkedSparseExtractor"),
    "MultiVolumeStreamer": ("zeroextract.formats.multi_volume", "MultiVolumeStreamer"),
    "MultiVolumeStreamReader": ("zeroextract.formats.multi_volume", "MultiVolumeStreamReader"),
    "VolumeInfo": ("zeroextract.formats.multi_volume", "VolumeInfo"),
    "RarFileEntry": ("zeroextract.formats.rar_sparse", "RarFileEntry"),
    "RarSparseExtractor": ("zeroextract.formats.rar_sparse", "RarSparseExtractor"),
    "is_rar_file": ("zeroextract.formats.rar_sparse", "is_rar_file"),
    "SevenZFileEntry": ("zeroextract.formats.sevenz_sparse", "SevenZFileEntry"),
    "SevenZSparseExtractor": ("zeroextract.formats.sevenz_sparse", "SevenZSparseExtractor"),
    "is_7z_file": ("zeroextract.formats.sevenz_sparse", "is_7z_file"),
    "BadZipSignatureError": ("zeroextract.formats.zip_reverse", "BadZipSignatureError"),
    "ChecksumError": ("zeroextract.formats.zip_reverse", "ChecksumError"),
    "CorruptArchiveError": ("zeroextract.formats.zip_reverse", "CorruptArchiveError"),
    "PathTraversalError": ("zeroextract.formats.zip_reverse", "PathTraversalError"),
    "UnsupportedCompressionError": ("zeroextract.formats.zip_reverse", "UnsupportedCompressionError"),
    "ZipEntry": ("zeroextract.formats.zip_reverse", "ZipEntry"),
    "ZipFormatError": ("zeroextract.formats.zip_reverse", "ZipFormatError"),
    "ZipReverseExtractor": ("zeroextract.formats.zip_reverse", "ZipReverseExtractor"),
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
    "ZipReverseExtractor",
    "ZipEntry",
    "ZipFormatError",
    "BadZipSignatureError",
    "CorruptArchiveError",
    "ChecksumError",
    "UnsupportedCompressionError",
    "PathTraversalError",
    "MultiVolumeStreamer",
    "MultiVolumeStreamReader",
    "VolumeInfo",
    "ChunkedSparseExtractor",
    "RarSparseExtractor",
    "is_rar_file",
    "RarFileEntry",
    "SevenZSparseExtractor",
    "is_7z_file",
    "SevenZFileEntry",
]
