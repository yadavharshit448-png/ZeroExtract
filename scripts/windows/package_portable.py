"""Create and verify the portable Windows GUI ZIP from a staged release build."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import zipfile

README = """ZeroExtract portable for Windows\n\nExtract all files, then double-click zeroextract-explorer.exe to open ZeroExtract.\nThis portable package does not register Explorer menus or install anything.\n\nThe normal extraction mode reclaims space from the source archive while extracting.\nUse the app's archive-preserving option if you need to keep the original archive.\n"""


def package(dist: Path, output: Path) -> None:
    files = {
        'zeroextract-explorer.exe': dist / 'zeroextract-explorer.exe',
        'LICENSE.txt': Path('LICENSE'),
    }
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for name, path in files.items():
            if not path.is_file():
                raise FileNotFoundError(path)
            zf.write(path, name)
        zf.writestr('README.txt', README)
    with zipfile.ZipFile(output) as zf:
        if set(zf.namelist()) != set(files) | {'README.txt'} or zf.testzip() is not None:
            raise RuntimeError('Portable package contents or CRC check failed')
        for name, path in files.items():
            if hashlib.sha256(zf.read(name)).digest() != hashlib.sha256(path.read_bytes()).digest():
                raise RuntimeError(f'Portable package differs from source: {name}')
    print(f'Verified {output.name}: {output.stat().st_size:,} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('dist', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    package(args.dist, args.output)
