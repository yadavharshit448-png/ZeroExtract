# Standalone console build: deliberately excludes the optional Qt GUI.
from pathlib import Path
import runpy
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct,
)

version = runpy.run_path(str(Path(SPECPATH) / 'zeroextract' / '__init__.py'))['__version__']
numbers = tuple(map(int, version.split('.'))) + (0,)
resource = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('FileVersion', version), StringStruct('ProductVersion', version),
        StringStruct('ProductName', 'ZeroExtract CLI'),
        StringStruct('OriginalFilename', 'zeroextract-cli.exe'),
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])],
)
a = Analysis(
    ['run_zeroextract.py'], pathex=[], binaries=[], datas=[], hiddenimports=[],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PySide6', 'shiboken6', 'zeroextract.cli.gui'], noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
EXE(pyz, a.scripts, a.binaries, a.datas, [], name='zeroextract-cli', console=True,
    icon=['zeroextract.ico'], version=resource, upx=False)
