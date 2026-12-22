#!/bin/sh
# Builds Vector.app into your Applications folder. Only needed again if this folder changes or the project moves:
# Vector's own code is read from here each time it opens. Rebuilding makes macOS ask for permissions again.
set -e
cd "$(dirname "$0")/.."
home="$PWD"
library=$(ls "$home"/tools/python/*/lib/libpython3.12.dylib | head -1)
app="${1:-$HOME/Applications/Vector.app}"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp launcher/Info.plist "$app/Contents/Info.plist"
cp launcher/Vector.icns "$app/Contents/Resources/Vector.icns"
clang -O2 -Wall "-DVECTOR_HOME=\"$home\"" "-DPYTHON_LIB=\"$library\"" -o "$app/Contents/MacOS/Vector" launcher/main.c
codesign --force --sign - "$app"
echo "Built $app"
