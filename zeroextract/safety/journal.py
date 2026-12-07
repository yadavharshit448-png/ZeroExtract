"""Crash-Safe Transaction Journal for ZeroExtract.

Maintains an atomic on-disk journal tracking completed members and unlinked
archive volumes, enabling seamless crash recovery and resumption.
"""

from __future__ import annotations

import ctypes
import copy
import errno
import json
import os
from pathlib import Path
import stat
import sys
import time
from typing import Any, Sequence

from zeroextract.safety.exceptions import JournalError


def sync_file(fd: int) -> None:
    """Flush file data before relying on it to reclaim source bytes."""
    if sys.platform == "darwin":
        import fcntl

        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
    else:
        os.fsync(fd)


def sync_parent(path: Path | str) -> None:
    """Persist the directory entry and any newly created ancestors on POSIX."""
    if os.name != "posix":
        return
    resolved_file = os.path.realpath(os.fspath(path))
    cur = os.path.dirname(resolved_file)
    parents: list[str] = []
    while cur:
        parents.append(cur)
        nxt = os.path.dirname(cur)
        if nxt == cur:
            break
        cur = nxt
    if not parents:
        return
    try:
        target_dev = os.stat(parents[0]).st_dev
    except OSError:
        target_dev = None
    dir_flag = getattr(os, "O_DIRECTORY", 0)
    for idx, parent in enumerate(parents):
        if idx > 0 and target_dev is not None:
            try:
                if os.stat(parent).st_dev != target_dev:
                    break
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EPERM, errno.EINVAL, errno.EROFS):
                    break
                raise
        try:
            fd = os.open(parent, os.O_RDONLY | dir_flag)
        except OSError as exc:
            if idx > 0 and exc.errno in (errno.EACCES, errno.EPERM, errno.EINVAL, errno.EROFS):
                break
            raise
        try:
            os.fsync(fd)
        except OSError as exc:
            if idx > 0 and exc.errno in (errno.EACCES, errno.EINVAL, errno.EROFS):
                break
            raise
        finally:
            os.close(fd)


def durable_replace(source: Path, target: Path) -> None:
    if os.name == "nt":
        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        move.restype = ctypes.c_int
        if not move(str(source), str(target), 0x1 | 0x8):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(source, target)
        sync_parent(target)


class JournalState(dict):
    """Journal state dictionary with helper methods for progress queries."""

    def get_chunk_offset(self, member_name: str) -> int:
        """Returns the recorded chunk byte offset for an in-flight member."""
        chunk_prog = self.get("chunk_progress", {})
        return chunk_prog.get(member_name, 0)


class _LoadOrCreateDescriptor:
    """Supports TransactionJournal.load_or_create(path) and journal.load_or_create()."""

    def __get__(self, obj: Any, objtype: Any = None) -> Any:
        if obj is None:
            def _cls_loader(path: str | os.PathLike) -> TransactionJournal:
                instance = objtype(path)
                instance._load_or_create_internal()
                return instance
            return _cls_loader
        else:
            def _inst_loader() -> JournalState:
                return obj._load_or_create_internal()
            return _inst_loader


class TransactionJournal:
    """Crash-safe journal logging extraction progress with atomic commits."""

    CURRENT_SCHEMA_VERSION = 1
    DEFAULT_JOURNAL_FILENAME = ".unpack_journal.json"
    SIDECAR_SUFFIX = ".zeroextract-journal.json"
    load_or_create = _LoadOrCreateDescriptor()

    @classmethod
    def sidecar_path_for(cls, archive_path: str | os.PathLike) -> Path:
        """Returns the archive-specific sidecar journal path beside the archive."""
        p = Path(archive_path)
        return p.with_name(f".{p.name}{cls.SIDECAR_SUFFIX}")

    @classmethod
    def resolve_journal_path(
        cls,
        archive_path: str | os.PathLike,
        output_dir: str | os.PathLike,
    ) -> tuple[Path, bool]:
        """Resolves the journal path, preferring sidecar and falling back to legacy in-output journal.

        Returns:
            Tuple of (journal_path, is_resumption).
        """
        sidecar = cls.sidecar_path_for(archive_path)
        if sidecar.exists():
            return sidecar, True
        legacy = Path(output_dir) / cls.DEFAULT_JOURNAL_FILENAME
        if legacy.exists():
            return legacy, True
        return sidecar, False

    def __init__(
        self,
        archive_or_journal_path: str | os.PathLike,
        journal_path: str | os.PathLike | None = None,
    ) -> None:
        raw_p = Path(archive_or_journal_path)

        if journal_path is not None:
            self._journal_p = Path(journal_path)
            self._archive_p = raw_p
        elif raw_p.name.endswith(".json") or raw_p.name == self.DEFAULT_JOURNAL_FILENAME:
            self._journal_p = raw_p
            self._archive_p = raw_p.parent
        else:
            self._archive_p = raw_p
            self._journal_p = raw_p.parent / self.DEFAULT_JOURNAL_FILENAME

        self._completed_members: dict[str, dict[str, Any]] = {}
        self._unlinked_volumes: set[str] = set()
        self._unlink_intent: set[str] = set()
        self._chunk_progress: dict[str, int] = {}
        self._planned_entries: list[dict[str, Any]] = []
        self._planned_entries_json = "[]"
        self._pending_zip_batch: list[str] = []
        self._active_staging: list[str] = []
        self._is_open = True
        self._ops_count = 0
        self._last_flush_time = 0.0

    @property
    def journal_path(self) -> str:
        """String path to the journal file on disk."""
        return str(self._journal_p)

    @classmethod
    def validate_journal_data(cls, data: Any, *, source: str | os.PathLike | None = None) -> dict[str, Any]:
        """Validates parsed journal JSON structure and schema version without mutating disk."""
        src_note = f" '{source}'" if source is not None else ""
        if not isinstance(data, dict):
            raise JournalError(
                f"Resume journal{src_note} has invalid top-level format (expected JSON object)."
            )

        schema_ver = data.get("schema_version", 1)
        if isinstance(schema_ver, bool) or not isinstance(schema_ver, int):
            raise JournalError(
                f"Resume journal{src_note} has invalid schema_version: {schema_ver!r}."
            )
        if schema_ver < 1 or schema_ver > cls.CURRENT_SCHEMA_VERSION:
            raise JournalError(
                f"Unsupported journal schema version: {schema_ver} "
                f"(max supported: {cls.CURRENT_SCHEMA_VERSION})"
            )

        arch_val = data.get("archive_path")
        if arch_val is not None and not isinstance(arch_val, str):
            raise JournalError(f"Resume journal{src_note} has invalid 'archive_path' field.")

        raw_completed = data.get("completed_members", {})
        normalized_completed: dict[str, dict[str, Any]] = {}
        if isinstance(raw_completed, dict):
            for k, v in raw_completed.items():
                if not isinstance(k, str) or not isinstance(v, dict):
                    raise JournalError(
                        f"Resume journal{src_note} has invalid 'completed_members' entry for {k!r}."
                    )
                normalized_completed[k] = dict(v)
        elif isinstance(raw_completed, list):
            for item in raw_completed:
                if not isinstance(item, str):
                    raise JournalError(
                        f"Resume journal{src_note} has non-string item in legacy 'completed_members' list."
                    )
                normalized_completed[item] = {}
        else:
            raise JournalError(
                f"Resume journal{src_note} has invalid 'completed_members' structure."
            )

        for list_key in ("unlinked_volumes", "unlink_intent", "active_staging", "pending_zip_batch"):
            raw_list = data.get(list_key, [])
            if not isinstance(raw_list, list) or not all(isinstance(x, str) for x in raw_list):
                raise JournalError(
                    f"Resume journal{src_note} has invalid '{list_key}' field."
                )

        chunk_prog = data.get("chunk_progress", {})
        if not isinstance(chunk_prog, dict) or not all(
            isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
            for k, v in chunk_prog.items()
        ):
            raise JournalError(
                f"Resume journal{src_note} has invalid 'chunk_progress' field."
            )

        planned = data.get("planned_entries", [])
        if not isinstance(planned, list) or not all(isinstance(x, dict) for x in planned):
            raise JournalError(
                f"Resume journal{src_note} has invalid 'planned_entries' field."
            )

        validated = dict(data)
        validated["schema_version"] = schema_ver
        validated["completed_members"] = normalized_completed
        validated.setdefault("unlinked_volumes", [])
        validated.setdefault("unlink_intent", [])
        validated.setdefault("active_staging", [])
        validated.setdefault("pending_zip_batch", [])
        validated.setdefault("chunk_progress", {})
        validated.setdefault("planned_entries", [])
        return validated

    @classmethod
    def validate_existing_file(cls, path: str | os.PathLike) -> dict[str, Any]:
        """Reads and validates an existing journal file without modifying it on disk."""
        j_path = Path(path)
        try:
            raw_text = j_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise JournalError(
                f"Resume journal '{j_path}' cannot be read ({exc}); keeping it intact on disk."
            ) from exc

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise JournalError(
                f"Resume journal '{j_path}' contains malformed JSON ({exc}); keeping it intact on disk."
            ) from exc

        return cls.validate_journal_data(data, source=j_path)

    @staticmethod
    def entry_record_id(filename: str, local_header_offset: int) -> str:
        """Returns a stable per-record identity for a ZIP entry."""
        return f"{int(local_header_offset)}:{filename}"

    @classmethod
    def resolve_completed_entries(
        cls,
        raw_completed: dict[str, dict[str, Any]] | list[str] | set[str],
        entries: Sequence[Any],
    ) -> dict[str, dict[str, Any]]:
        """Resolves recorded completions against archive entries using record identity.

        Legacy name-only entries are migrated only when the filename matches a single
        unambiguous entry in ``entries``.
        """
        if isinstance(raw_completed, dict):
            comp_map: dict[str, dict[str, Any]] = {
                str(k): (dict(v) if isinstance(v, dict) else {})
                for k, v in raw_completed.items()
            }
        else:
            comp_map = {str(name): {} for name in raw_completed}

        def _fname(e: Any) -> str:
            return e["filename"] if isinstance(e, dict) else str(getattr(e, "filename", getattr(e, "name", "")))

        def _offset(e: Any) -> int | None:
            if isinstance(e, dict):
                return e.get("local_header_offset")
            return getattr(e, "local_header_offset", None)

        by_name: dict[str, list[Any]] = {}
        record_keys: set[str] = set()
        for e in entries:
            fn = _fname(e)
            by_name.setdefault(fn, []).append(e)
            off = _offset(e)
            if off is not None:
                record_keys.add(cls.entry_record_id(fn, off))

        resolved: dict[str, dict[str, Any]] = {}
        for key, meta in comp_map.items():
            if key in record_keys:
                resolved[key] = meta
                continue

            # Legacy or name-only entry: migrate only when match is unambiguous.
            target_name = meta.get("filename") if isinstance(meta.get("filename"), str) else key
            matches = by_name.get(target_name, [])
            if len(matches) == 1:
                m = matches[0]
                off = _offset(m)
                rec_key = cls.entry_record_id(target_name, off) if off is not None else target_name
                resolved[rec_key] = meta
            elif len(matches) > 1:
                raise JournalError(
                    f"Ambiguous legacy journal completion entry '{target_name}' matches {len(matches)} archive records."
                )

        return resolved

    def _load_or_create_internal(self) -> dict[str, Any]:
        """Loads state from disk if present, or initializes a new journal."""
        if self._journal_p.exists():
            try:
                data = self.validate_existing_file(self._journal_p)
            except Exception:
                # Never overwrite an unreadable or incompatible journal during GC (__del__).
                self._is_open = False
                raise
            self._completed_members = dict(data["completed_members"])
            self._unlinked_volumes = set(data["unlinked_volumes"])
            self._unlink_intent = set(data["unlink_intent"])
            self._chunk_progress = dict(data["chunk_progress"])
            self._planned_entries = copy.deepcopy(data["planned_entries"])
            self._planned_entries_json = json.dumps(self._planned_entries)
            self._pending_zip_batch = list(data["pending_zip_batch"])
            self._active_staging = list(data.get("active_staging", []))
            return JournalState(data)

        # New journal file initialization
        state = self._build_state_dict()
        self._flush()
        return JournalState(copy.deepcopy(state))

    def set_planned_entries(self, entries: list[dict[str, Any]]) -> None:
        """Stores planned archive entries in journal for crash resilience."""
        planned = copy.deepcopy(entries)
        encoded = json.dumps(planned)
        self._planned_entries = planned
        self._planned_entries_json = encoded
        self._flush()

    def get_planned_entries(self) -> list[dict[str, Any]]:
        """Returns planned archive entries from journal."""
        return copy.deepcopy(self._planned_entries)

    def begin_zip_batch(self, entries: Sequence[Any]) -> None:
        """Durably declare entries before publishing any output in a batch."""
        if self._pending_zip_batch:
            raise JournalError("Resolve the previous ZIP batch before beginning another.")
        self._pending_zip_batch = [self.entry_record_id(e.filename, e.local_header_offset) for e in entries]
        self._flush()

    def commit_zip_batch(self, entries: Sequence[Any]) -> None:
        """Durably record a fully published batch before truncating its source."""
        ids = [self.entry_record_id(e.filename, e.local_header_offset) for e in entries]
        if ids != self._pending_zip_batch:
            raise JournalError("ZIP batch completion does not match its durable intent.")
        for entry, key in zip(entries, ids):
            self._completed_members[key] = {
                "filename": entry.filename,
                "local_header_offset": int(entry.local_header_offset),
                "uncompressed_size": int(entry.uncompressed_size),
                "crc32": int(entry.crc32) & 0xFFFFFFFF,
            }
        self._pending_zip_batch = []
        self._flush()

    def resolve_zip_batch(self, verified_entries: Sequence[Any]) -> None:
        """Record caller-verified published outputs and release the old intent.

        The caller must verify every accepted output and ensure the archive still
        contains all unaccepted pending entries before invoking this method.
        """
        allowed = set(self._pending_zip_batch)
        ids = [self.entry_record_id(e.filename, e.local_header_offset) for e in verified_entries]
        if not allowed or len(ids) != len(set(ids)) or not set(ids).issubset(allowed):
            raise JournalError("Invalid ZIP batch recovery entries.")
        for entry, key in zip(verified_entries, ids):
            self._completed_members[key] = {
                "filename": entry.filename,
                "local_header_offset": int(entry.local_header_offset),
                "uncompressed_size": int(entry.uncompressed_size),
                "crc32": int(entry.crc32) & 0xFFFFFFFF,
            }
        self._pending_zip_batch = []
        self._flush()

    def record_chunk_progress(self, member_name: str, chunk_offset: int) -> None:
        """Records byte progress for an in-flight sparse chunked extraction.

        Args:
            member_name: Archive member filename.
            chunk_offset: Byte offset successfully written.
        """
        self._chunk_progress[member_name] = chunk_offset
        self._ops_count += 1
        self._flush()
        self._last_flush_time = time.monotonic()

    def get_chunk_offset(self, member_name: str) -> int:
        """Returns the recorded chunk byte offset for an in-flight member."""
        return self._chunk_progress.get(member_name, 0)

    @property
    def active_staging(self) -> list[str]:
        """Returns staging file paths currently owned by this extraction session."""
        return list(self._active_staging)

    def record_staging(self, stage_path: str | os.PathLike, *, flush: bool = True) -> None:
        """Persists an active staging path before exclusive file creation starts."""
        norm = str(Path(stage_path))
        if norm not in self._active_staging:
            self._active_staging.append(norm)
            self._ops_count += 1
            if flush:
                self._flush()
                self._last_flush_time = time.monotonic()

    def clear_staging(
        self,
        stage_path: str | os.PathLike | None = None,
        *,
        flush: bool = True,
    ) -> None:
        """Removes a committed or cleaned staging path from session ownership."""
        if stage_path is None:
            changed = bool(self._active_staging)
            self._active_staging.clear()
        else:
            norm = os.path.normcase(str(Path(stage_path))) if os.name == "nt" else str(Path(stage_path))
            kept = [
                p
                for p in self._active_staging
                if (os.path.normcase(str(Path(p))) if os.name == "nt" else str(Path(p))) != norm
            ]
            changed = len(kept) != len(self._active_staging)
            self._active_staging = kept
        if changed:
            self._ops_count += 1
            if flush:
                self._flush()
                self._last_flush_time = time.monotonic()

    def mark_completed(
        self,
        member_name: str,
        uncompressed_size: int = 0,
        crc32: int = 0,
        flush: bool = False,
        *,
        record_id: str | None = None,
        local_header_offset: int | None = None,
        stage_path: str | os.PathLike | None = None,
    ) -> None:
        """Records a successfully extracted and verified archive member.

        Args:
            member_name: Archive member filename.
            uncompressed_size: Size in bytes of uncompressed file.
            crc32: 32-bit CRC checksum.
            flush: If True, forces an immediate on-disk flush.
            record_id: Optional stable per-record identity key.
            local_header_offset: Optional archive byte offset of the record.
            stage_path: Optional completed staging file path to clear from session ownership.
        """
        key = record_id or member_name
        record: dict[str, Any] = {
            "uncompressed_size": int(uncompressed_size),
            "crc32": int(crc32) & 0xFFFFFFFF,
        }
        if record_id is not None:
            record["filename"] = member_name
        if local_header_offset is not None:
            record["local_header_offset"] = int(local_header_offset)
        self._completed_members[key] = record
        if stage_path is not None:
            self.clear_staging(stage_path, flush=False)
        else:
            self._active_staging.clear()
        self._ops_count += 1
        now = time.monotonic()
        if flush or self._ops_count <= 5 or (now - self._last_flush_time >= 0.05):
            self._flush()
            self._last_flush_time = now

    def is_completed(self, member_name: str) -> bool:
        """Checks if a member was already verified and written to disk."""
        if member_name in self._completed_members:
            return True
        return any(
            isinstance(v, dict) and v.get("filename") == member_name
            for v in self._completed_members.values()
        )

    @property
    def completed_members(self) -> dict[str, dict[str, Any]]:
        """Returns a copy of recorded completed member metadata."""
        return {k: dict(v) for k, v in self._completed_members.items()}

    @property
    def completed_member_names(self) -> set[str]:
        """Returns the set of member names recorded as completed."""
        names: set[str] = set()
        for k, v in self._completed_members.items():
            if isinstance(v, dict) and isinstance(v.get("filename"), str):
                names.add(v["filename"])
            else:
                names.add(k)
        return names

    def record_unlink_intent(self, volume_name: str, flush: bool = True) -> None:
        """Records intent to unlink an archive volume BEFORE performing the unlink."""
        self._unlink_intent.add(volume_name)
        self._ops_count += 1
        if flush:
            self._flush()
            self._last_flush_time = time.monotonic()

    @property
    def unlink_intent_volumes(self) -> set[str]:
        """Returns volume names whose unlink intent has been journaled."""
        return set(self._unlink_intent)

    def mark_volume_unlinked(self, volume_name: str, flush: bool = True) -> None:
        """Records that an archive volume has been safely deleted.

        Args:
            volume_name: Filename of the deleted volume.
            flush: If True, forces an immediate on-disk flush.
        """
        self._unlink_intent.add(volume_name)
        self._unlinked_volumes.add(volume_name)
        self._ops_count += 1
        self._flush()
        self._last_flush_time = time.monotonic()

    def flush(self) -> None:
        """Explicitly flushes pending journal state to disk."""
        self._flush()

    def close(self, success: bool = False) -> None:
        """Closes the journal, deleting it on 100% successful extraction."""
        if not success:
            self._flush()
        self._is_open = False
        if success and self._journal_p.exists():
            self._clear_readonly(self._journal_p)
            try:
                self._journal_p.unlink()
            except OSError:
                pass

    def __del__(self) -> None:
        try:
            if getattr(self, "_is_open", False):
                self._flush()
        except Exception:
            pass

    def _build_state_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.CURRENT_SCHEMA_VERSION,
            "archive_path": str(self._archive_p),
            "completed_members": self._completed_members,
            "unlinked_volumes": sorted(self._unlinked_volumes),
            "unlink_intent": sorted(self._unlink_intent),
            "active_staging": list(self._active_staging),
            "pending_zip_batch": list(self._pending_zip_batch),
            "chunk_progress": self._chunk_progress,
            "planned_entries": getattr(self, "_planned_entries", []),
        }

    def _flush(self) -> None:
        """Atomically commits current state to disk."""
        if not self._is_open:
            return

        self._journal_p.parent.mkdir(parents=True, exist_ok=True)
        if self._journal_p.exists():
            self._clear_readonly(self._journal_p)

        tmp_p = self._journal_p.with_name(self._journal_p.name + ".tmp")
        state = self._build_state_dict()
        # The manifest is immutable between set_planned_entries calls. Avoid
        # repeatedly encoding it for every durable completion checkpoint.
        state.pop("planned_entries")
        raw_json = json.dumps(state)[:-1] + ', "planned_entries": ' + self._planned_entries_json + '}'

        try:
            with open(tmp_p, "w", encoding="utf-8") as f:
                f.write(raw_json)
                f.flush()
                sync_file(f.fileno())

            durable_replace(tmp_p, self._journal_p)
        except Exception:
            if tmp_p.exists():
                try:
                    tmp_p.unlink()
                except OSError:
                    pass
            raise

    def _clear_readonly(self, path: Path) -> None:
        """Clears read-only attribute if set."""
        try:
            if sys.platform == "win32":
                ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x80)
            else:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except Exception:
            pass


__all__ = ["TransactionJournal"]
