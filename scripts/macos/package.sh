#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."
arch=$(uname -m)
version=$(python -m zeroextract --version | cut -d ' ' -f 2)
app=dist/ZeroExtract.app
dmg="dist/ZeroExtract-${version}-macOS-${arch}.dmg"

python -m PyInstaller --clean --noconfirm scripts/macos/ZeroExtract.spec
staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT
ditto "$app" "$staging/ZeroExtract.app"
ln -s /Applications "$staging/Applications"
hdiutil create -ov -srcfolder "$staging" -volname ZeroExtract -format UDZO "$dmg"
