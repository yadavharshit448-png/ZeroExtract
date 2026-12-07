"""Verify the small Windows CLI against real disposable archives."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def smoke(binary: Path, version: str) -> None:
    def run(*args: str) -> str:
        result = subprocess.run([str(binary), *args], capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise RuntimeError(f"{args!r}: exit {result.returncode}: {result.stderr}")
        return result.stdout

    if run('--version').strip() != f'zeroextract {version}':
        raise RuntimeError('Unexpected CLI version')
    if '--keep-archive' not in run('--help'):
        raise RuntimeError('CLI help does not advertise --keep-archive')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        payload = b'ZeroExtract standalone CLI smoke test\n'
        for keep in (False, True):
            archive = root / ('keep.zip' if keep else 'normal.zip')
            with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr('nested/file.txt', payload)
            before = hashlib.sha256(archive.read_bytes()).digest()
            run(str(archive), '--quiet', *(['--keep-archive'] if keep else []))
            if (root / archive.stem / 'nested' / 'file.txt').read_bytes() != payload:
                raise RuntimeError('Extracted file did not match')
            if keep and hashlib.sha256(archive.read_bytes()).digest() != before:
                raise RuntimeError('--keep-archive changed the source')
            if not keep and archive.stat().st_size != 0:
                raise RuntimeError('Normal extraction did not truncate source')
    print(f'Verified {binary.name}: {binary.stat().st_size:,} bytes')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python tests/smoke_windows_cli.py <executable> <version>')
    smoke(Path(sys.argv[1]).resolve(), sys.argv[2])
