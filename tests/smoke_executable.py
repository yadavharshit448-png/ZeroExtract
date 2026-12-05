"""Exercise the release candidate using only temporary source archives."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib


RAR4_SIGNATURE = b"Rar!\x1a\x07\x00"


def _hashes(data: bytes) -> tuple[str, int, str]:
    return (
        hashlib.sha256(data).hexdigest(),
        zlib.crc32(data) & 0xFFFFFFFF,
        hashlib.md5(data).hexdigest(),
    )


def _rar4_header(kind: int, flags: int, body: bytes) -> bytes:
    raw = struct.pack("<BHH", kind, flags, len(body) + 7) + body
    return struct.pack("<H", zlib.crc32(raw) & 0xFFFF) + raw


def _make_rar4_store_set(
    root: Path, stem: str, member_name: str, payload: bytes, parts: int = 3
) -> list[Path]:
    volumes: list[Path] = []
    full_crc = zlib.crc32(payload) & 0xFFFFFFFF
    name_bytes = member_name.encode("ascii")
    for i in range(parts):
        slice_data = payload[len(payload) * i // parts : len(payload) * (i + 1) // parts]
        flags = 0x8000 | int(i > 0) | (2 if i < parts - 1 else 0)
        crc_field = full_crc if i == parts - 1 else (zlib.crc32(slice_data) & 0xFFFFFFFF)
        body = (
            struct.pack(
                "<IIBIIBBHI",
                len(slice_data),
                len(payload),
                2,
                crc_field,
                0,
                20,
                0x30,
                len(name_bytes),
                0x20,
            )
            + name_bytes
        )
        vol = root / f"{stem}.part{i + 1:02}.rar"
        vol.write_bytes(
            RAR4_SIGNATURE
            + _rar4_header(0x73, 1, bytes(6))
            + _rar4_header(0x74, flags, body)
            + slice_data
            + _rar4_header(0x7B, int(i < parts - 1), b"")
        )
        volumes.append(vol)
    return volumes


def _verify_extracted_file(path: Path, expected: bytes, label: str) -> None:
    if not path.exists():
        raise RuntimeError(f"Missing extracted file for {label}: {path}")
    actual = path.read_bytes()
    if _hashes(actual) != _hashes(expected):
        raise RuntimeError(
            f"Hash mismatch for {label} ({path}): "
            f"expected={_hashes(expected)}, actual={_hashes(actual)}"
        )


def smoke(binary: Path) -> None:
    exe = str(binary)

    ver_proc = subprocess.run([exe, "--version"], capture_output=True, text=True)
    if ver_proc.returncode != 0 or "zeroextract" not in ver_proc.stdout.lower():
        raise RuntimeError(
            f"Unexpected --version result rc={ver_proc.returncode}: "
            f"stdout={ver_proc.stdout!r}, stderr={ver_proc.stderr!r}"
        )

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        # 1. Single ZIP: --dry-run + real extraction + hash/cleanup verification
        zip_archive = root / "example.zip"
        zip_payload = os.urandom(1024 * 1024)
        meta_payload = b"zeroextract-smoke-metadata\n"
        with zipfile.ZipFile(zip_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("data.bin", zip_payload)
            zf.writestr("sub/meta.txt", meta_payload)

        zip_before_sha = hashlib.sha256(zip_archive.read_bytes()).hexdigest()
        dry_zip = subprocess.run([exe, str(zip_archive), "--dry-run"], capture_output=True, text=True)
        if dry_zip.returncode != 0:
            raise RuntimeError(f"ZIP --dry-run failed rc={dry_zip.returncode}: {dry_zip.stderr}")
        if (
            hashlib.sha256(zip_archive.read_bytes()).hexdigest() != zip_before_sha
            or (root / "example").exists()
        ):
            raise RuntimeError("ZIP --dry-run mutated the archive or created destination")

        ext_zip = subprocess.run([exe, str(zip_archive), "--quiet"], capture_output=True, text=True)
        if ext_zip.returncode != 0:
            raise RuntimeError(f"ZIP extraction failed rc={ext_zip.returncode}: {ext_zip.stderr}")
        _verify_extracted_file(root / "example" / "data.bin", zip_payload, "zip:data.bin")
        _verify_extracted_file(root / "example" / "sub" / "meta.txt", meta_payload, "zip:sub/meta.txt")
        if zip_archive.stat().st_size != 0:
            raise RuntimeError(f"Expected ZIP archive truncated to 0, got {zip_archive.stat().st_size}")
        if list((root / "example").rglob("*.unpack_part")) or list(root.glob(".*journal*")):
            raise RuntimeError("Leftover temporary or journal files after ZIP extraction")

        # 2. Multipart RAR4 Store: --dry-run + real extraction + hash/cleanup verification
        rar_payload = os.urandom(768 * 1024)
        rar_vols = _make_rar4_store_set(root, "rar_pack", "assets/payload.bin", rar_payload, parts=3)
        rar_before_shas = [hashlib.sha256(v.read_bytes()).hexdigest() for v in rar_vols]

        dry_rar = subprocess.run([exe, str(rar_vols[0]), "--dry-run"], capture_output=True, text=True)
        if dry_rar.returncode != 0:
            raise RuntimeError(f"RAR4 Store --dry-run failed rc={dry_rar.returncode}: {dry_rar.stderr}")
        if (root / "rar_pack").exists():
            raise RuntimeError("RAR4 Store --dry-run created destination directory")
        for vol, expected_sha in zip(rar_vols, rar_before_shas):
            if not vol.exists() or hashlib.sha256(vol.read_bytes()).hexdigest() != expected_sha:
                raise RuntimeError(f"RAR4 Store --dry-run altered volume {vol}")

        ext_rar = subprocess.run([exe, str(rar_vols[0]), "--quiet"], capture_output=True, text=True)
        if ext_rar.returncode != 0:
            raise RuntimeError(f"RAR4 Store extraction failed rc={ext_rar.returncode}: {ext_rar.stderr}")
        _verify_extracted_file(
            root / "rar_pack" / "assets" / "payload.bin",
            rar_payload,
            "rar4_store:assets/payload.bin",
        )
        if any(v.exists() for v in rar_vols):
            raise RuntimeError("Expected all multipart RAR4 Store volumes to be unlinked")
        if list((root / "rar_pack").rglob("*.unpack_part")) or list(root.glob(".*rar-store*")):
            raise RuntimeError("Leftover temporary or sidecar files after RAR4 Store extraction")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.stderr.write("Usage: python tests/smoke_executable.py <path-to-zeroextract-executable>\n")
        sys.exit(2)
    smoke(Path(sys.argv[1]).resolve())
