# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['run_zeroextract.py'],
    pathex=[],
    binaries=[],
    datas=[('zeroextract.ico', '.')],
    hiddenimports=['zeroextract.cli.gui'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct,
)
from pathlib import Path
import runpy

version = runpy.run_path(str(Path(SPECPATH) / "zeroextract" / "__init__.py"))["__version__"]
numbers = tuple(map(int, version.split("."))) + (0,)
for name, console in [("zeroextract", True), ("zeroextract-explorer", False)]:
    resource = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable("040904B0", [
            StringStruct("FileVersion", version), StringStruct("ProductVersion", version),
            StringStruct("ProductName", "ZeroExtract"), StringStruct("OriginalFilename", name + ".exe"),
        ])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])],
    )
    EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name, console=console,
        icon=["zeroextract.ico"], version=resource, upx=False)
