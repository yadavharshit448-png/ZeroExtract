# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import runpy
import struct

from PyInstaller.config import CONF


root = Path(SPECPATH).resolve().parents[1]
ico = root / "zeroextract.ico"
version = runpy.run_path(str(root / "zeroextract" / "__init__.py"))["__version__"]

# The Windows icon already contains PNG images at the sizes needed by Finder.
ico_data = ico.read_bytes()
icon_types = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07", 256: b"ic08"}
images = []
for index in range(struct.unpack_from("<H", ico_data, 4)[0]):
    width, height, _, _, _, _, size, offset = struct.unpack_from("<BBBBHHII", ico_data, 6 + index * 16)
    width, height = width or 256, height or 256
    png = ico_data[offset : offset + size]
    if width == height and width in icon_types and png.startswith(b"\x89PNG\r\n\x1a\n"):
        images.append(struct.pack(">4sI", icon_types[width], len(png) + 8) + png)
if not images:
    raise ValueError("zeroextract.ico contains no PNG images for the macOS app icon")
icon_payload = b"".join(images)
icon = Path(CONF["workpath"]) / "ZeroExtract.icns"
icon.parent.mkdir(parents=True, exist_ok=True)
icon.write_bytes(struct.pack(">4sI", b"icns", len(icon_payload) + 8) + icon_payload)

a = Analysis(
    [str(root / "run_zeroextract.py")],
    pathex=[str(root)],
    datas=[(str(ico), ".")],
    hiddenimports=["zeroextract.cli.gui"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ZeroExtract", console=False, upx=False)
collected = COLLECT(exe, a.binaries, a.datas, name="ZeroExtract", upx=False)
app = BUNDLE(
    collected,
    name="ZeroExtract.app",
    bundle_identifier="io.github.yadavharshit448-png.ZeroExtract",
    icon=str(icon),
    version=version,
    info_plist={
        "CFBundleDisplayName": "ZeroExtract",
        "CFBundleVersion": version,
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Archive",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.zip-archive", "com.rarlab.rar-archive", "org.7-zip.7-zip-archive"],
            },
            {
                "CFBundleTypeName": "Split archive",
                "CFBundleTypeRole": "Viewer",
                "LSHandlerRank": "Alternate",
                # Finder requires explicit suffixes. Multipart .partN.rar uses the RAR claim above.
                "CFBundleTypeExtensions": (
                    [f"{part:03d}" for part in range(1, 100)]
                    + [f"z{part:02d}" for part in range(1, 100)]
                    + [f"r{part:02d}" for part in range(100)]
                ),
            },
        ],
    },
)
