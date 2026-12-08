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
# Qt's generic hooks collect plugins for rendering QML, PDFs, and OpenGL.
# ZeroExtract uses raster QWidget painting and does not load those plugins.
def used_windows_binary(binary):
    name = binary[0].replace("\\", "/").lower()
    if not name.startswith("pyside6/"):
        return True
    unused = {
        "pyside6/opengl32sw.dll",
        "pyside6/qt6opengl.dll",
        "pyside6/qt6pdf.dll",
        "pyside6/qt6qml.dll",
        "pyside6/qt6qmlmodels.dll",
        "pyside6/qt6quick.dll",
        "pyside6/plugins/imageformats/qpdf.dll",
    }
    return name not in unused and not name.startswith("pyside6/plugins/qmltooling/")


a.binaries = [binary for binary in a.binaries if used_windows_binary(binary)]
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
