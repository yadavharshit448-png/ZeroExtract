"""Shared read-only archive recognition and normalized entry inspection.

Used by both GUI archive preview and preflight orchestration so format detection
and resume sidecar recognition never drift between callers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
from typing import Any
import zipfile


@dataclass
class ArchiveEntry:
    """Normalized read-only metadata for a single file or directory inside an archive."""

    name: str
    size: int
    packed_size: int
    is_dir: bool


@dataclass
class ArchiveInspection:
    """Normalized read-only archive recognition and entry listing result."""

    kind: str
    archive_path: str
    volumes: list[str] = field(default_factory=list)
    entries: list[ArchiveEntry] = field(default_factory=list)
    is_resume: bool = False
    journal_path: str | None = None
    raw_state: dict[str, Any] | None = None


def matches_rar_store_sidecar_candidate(arch_norm: Path) -> bool:
    """True when ``arch_norm`` could belong to a RAR4 Store resume manifest."""
    suffix_l = arch_norm.suffix.lower()
    return (
        arch_norm.name.endswith(".rar-store-journal.json")
        or suffix_l == ".rar"
        or bool(re.match(r"^\.r\d{2,}$", suffix_l))
        or bool(re.match(r"^\.\d{3,}$", suffix_l))
    )


def matches_multipart_zip_sidecar_candidate(arch_norm: Path) -> bool:
    """True when ``arch_norm`` could belong to a multipart ZIP resume manifest."""
    suffix_l = arch_norm.suffix.lower()
    name_l = arch_norm.name.lower()
    return (
        arch_norm.name.endswith(".zip-multi-journal.json")
        or suffix_l == ".zip"
        or bool(re.match(r"^\.z\d{2,}$", suffix_l))
        or bool(re.match(r"^.*\.zip\.\d+$", name_l))
        or bool(re.match(r"^\.\d{3,}$", suffix_l))
    )


def is_tar_archive_name(archive: Path) -> bool:
    return archive.name.lower().endswith(
        (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
    )


def inspect_archive(
    archive_path: str | os.PathLike,
    *,
    password: str | None = None,
    recover: bool = False,
) -> ArchiveInspection:
    """Recognizes archive format/resume sidecar and returns normalized entries without mutating files."""
    from zeroextract.formats import rar_store
    from zeroextract.formats.multi_volume import (
        MultiVolumeStreamer,
        ZIP_JOURNAL_SUFFIX,
        default_output_dir,
        zip_journal_sidecar,
    )
    from zeroextract.formats.rar_sparse import RarSparseExtractor, is_rar_file
    from zeroextract.formats.sevenz_sparse import SevenZSparseExtractor, is_7z_file
    from zeroextract.formats.zip_reverse import ZipReverseExtractor

    arch_path = Path(archive_path)
    parent_resolved = arch_path.parent.resolve() if arch_path.parent.exists() else arch_path.parent
    arch_norm = parent_resolved / arch_path.name

    store_sc = (
        arch_norm if arch_norm.name.endswith(rar_store.SUFFIX) else rar_store.sidecar(arch_norm)
    ).resolve()
    if store_sc.exists() and matches_rar_store_sidecar_candidate(arch_norm):
        state = rar_store.load_manifest(store_sc)
        vols = [str((store_sc.parent / name).resolve()) for name, _ in state.get("volumes", [])]
        entries = [
            ArchiveEntry(
                name=m["name"].replace("\\", "/"),
                size=int(m.get("size", 0)),
                packed_size=int(m.get("size", 0)),
                is_dir=bool(m.get("dir", False)),
            )
            for m in state.get("members", [])
        ]
        return ArchiveInspection(
            kind="rar4_store_resume",
            archive_path=str(arch_norm),
            volumes=vols or [str(arch_norm)],
            entries=entries,
            is_resume=True,
            journal_path=str(store_sc),
            raw_state=state,
        )

    zip_sc = (
        arch_norm if arch_norm.name.endswith(ZIP_JOURNAL_SUFFIX) else zip_journal_sidecar(arch_norm)
    ).resolve()
    if zip_sc.exists() and matches_multipart_zip_sidecar_candidate(arch_norm):
        state = rar_store.load_manifest(zip_sc)
        vols = [str((zip_sc.parent / entry[0]).resolve()) for entry in state.get("volumes", [])]
        entries = [
            ArchiveEntry(
                name=m["filename"].replace("\\", "/"),
                size=int(m.get("uncompressed_size", 0)),
                packed_size=int(m.get("compressed_size", 0)),
                is_dir=bool(m.get("is_dir", False)),
            )
            for m in state.get("members", [])
        ]
        return ArchiveInspection(
            kind="multipart_zip_resume",
            archive_path=str(arch_norm),
            volumes=vols or [str(arch_norm)],
            entries=entries,
            is_resume=True,
            journal_path=str(zip_sc),
            raw_state=state,
        )

    if is_tar_archive_name(arch_path):
        from zeroextract.formats.tar_native import plan_tar

        plan = plan_tar(arch_path, default_output_dir(arch_path), check_output_collisions=False)
        return ArchiveInspection(
            kind="tar",
            archive_path=str(plan.archive),
            volumes=[str(plan.archive)],
            entries=[
                ArchiveEntry(member.name, member.size, 0, member.is_dir)
                for member in plan.members
            ],
        )

    streamer = MultiVolumeStreamer(first_volume_path=str(arch_path))
    volumes = streamer.discover_volumes(str(arch_path))
    first_path = Path(volumes[0]) if len(volumes) > 1 else arch_path

    if is_rar_file(first_path):
        rar_entries = RarSparseExtractor(
            first_path,
            volumes=volumes if len(volumes) > 1 else None,
        ).get_entries(password=password)
        return ArchiveInspection(
            kind="rar",
            archive_path=str(first_path),
            volumes=volumes,
            entries=[
                ArchiveEntry(
                    name=e.name.replace("\\", "/"),
                    size=e.unpacked_size,
                    packed_size=e.packed_size,
                    is_dir=e.is_dir,
                )
                for e in rar_entries
            ],
        )

    if is_7z_file(first_path):
        if len(volumes) == 1 and password is None:
            from zeroextract.formats.sevenz_index import Unsupported7z, read_archive_index

            try:
                members = read_archive_index(first_path)
            except Unsupported7z:
                pass
            else:
                return ArchiveInspection(
                    kind="7z",
                    archive_path=str(first_path),
                    volumes=volumes,
                    entries=[
                        ArchiveEntry(
                            name=member.name,
                            size=member.stream.size if member.stream else 0,
                            packed_size=member.stream.packed_size if member.stream else 0,
                            is_dir=member.is_dir,
                        )
                        for member in members
                    ],
                )
        sz_entries = SevenZSparseExtractor(first_path).get_entries(password=password)
        return ArchiveInspection(
            kind="7z",
            archive_path=str(first_path),
            volumes=volumes,
            entries=[
                ArchiveEntry(
                    name=e.name.replace("\\", "/"),
                    size=e.size,
                    packed_size=e.packed_size,
                    is_dir=e.is_dir,
                )
                for e in sz_entries
            ],
        )

    if len(volumes) > 1:
        reader = streamer.open_stream(str(arch_path))
        items: list[ArchiveEntry] = []
        try:
            with zipfile.ZipFile(reader, "r") as zf:
                for info in zf.infolist():
                    items.append(
                        ArchiveEntry(
                            name=info.filename.replace("\\", "/"),
                            size=info.file_size,
                            packed_size=info.compress_size,
                            is_dir=info.is_dir(),
                        )
                    )
        finally:
            reader.close()
        return ArchiveInspection(
            kind="multipart_zip",
            archive_path=str(first_path),
            volumes=volumes,
            entries=items,
        )

    items = []
    try:
        with zipfile.ZipFile(arch_path, "r") as zf:
            for info in zf.infolist():
                items.append(
                    ArchiveEntry(
                        name=info.filename.replace("\\", "/"),
                        size=info.file_size,
                        packed_size=info.compress_size,
                        is_dir=info.is_dir(),
                    )
                )
    except zipfile.BadZipFile:
        if not recover:
            raise
        rec_entries = ZipReverseExtractor(str(arch_path), password=password).scan_local_headers_for_recovery()
        items = [
            ArchiveEntry(
                name=e.filename.replace("\\", "/"),
                size=e.uncompressed_size,
                packed_size=e.compressed_size,
                is_dir=e.is_dir,
            )
            for e in rec_entries
        ]

    return ArchiveInspection(
        kind="zip",
        archive_path=str(arch_path),
        volumes=volumes,
        entries=items,
    )


__all__ = [
    "ArchiveEntry",
    "ArchiveInspection",
    "inspect_archive",
    "matches_multipart_zip_sidecar_candidate",
    "matches_rar_store_sidecar_candidate",
]
