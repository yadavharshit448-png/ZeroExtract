"""Verify an installed macOS bundle through Launch Services and the CLI."""

from pathlib import Path
import plistlib
import subprocess
import sys

from smoke_executable import smoke


CHECK_WINDOW = """
import AppKit
import CoreGraphics

let path = CommandLine.arguments[1]
let deadline = Date().addingTimeInterval(25)
while Date() < deadline {
    if let app = NSWorkspace.shared.runningApplications.first(where: {
        $0.bundleURL?.resolvingSymlinksInPath().path == path
    }), let windows = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]] {
        let hasWindow = windows.contains { window in
            guard window[kCGWindowOwnerPID as String] as? Int32 == app.processIdentifier,
                  window[kCGWindowLayer as String] as? Int == 0,
                  let bounds = window[kCGWindowBounds as String] as? [String: Double]
            else { return false }
            return bounds["Width", default: 0] >= 400 && bounds["Height", default: 0] >= 300
        }
        if hasWindow {
            print("ZeroExtract opened a desktop window through Launch Services")
            app.terminate()
            exit(0)
        }
    }
    Thread.sleep(forTimeInterval: 0.25)
}
fputs("ZeroExtract did not open a desktop window\\n", stderr)
exit(1)
"""


def main(app: Path, expected_version: str, expected_arch: str) -> None:
    contents = app / "Contents"
    with (contents / "Info.plist").open("rb") as manifest:
        metadata = plistlib.load(manifest)
    assert metadata["CFBundleShortVersionString"] == expected_version
    assert metadata["CFBundleVersion"] == expected_version
    assert (contents / "Resources" / metadata["CFBundleIconFile"]).is_file()
    document_types = metadata["CFBundleDocumentTypes"]
    assert all(document_type["LSHandlerRank"] == "Alternate" for document_type in document_types)
    assert {"public.zip-archive", "com.rarlab.rar-archive", "org.7-zip.7-zip-archive"} <= {
        uti for document_type in document_types for uti in document_type.get("LSItemContentTypes", ())
    }
    assert {"001", "002", "z01", "z02", "r00", "r01"} <= {
        extension for document_type in document_types for extension in document_type.get("CFBundleTypeExtensions", ())
    }
    binary = contents / "MacOS" / metadata["CFBundleExecutable"]
    arch = subprocess.check_output(["lipo", "-archs", binary], text=True).strip()
    assert arch == expected_arch, f"Expected {expected_arch}, got {arch}"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    assert subprocess.check_output([binary, "--version"], text=True).strip() == f"zeroextract {expected_version}"
    smoke(binary)
    subprocess.run(["open", "-n", app], check=True, timeout=30)
    subprocess.run(["swift", "-", app], input=CHECK_WINDOW, text=True, check=True, timeout=90)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3])
