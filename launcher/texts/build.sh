#!/bin/sh
# Builds Vector Texts, the helper for Vector's own Messages account. Rebuilding it means allowing Full Disk Access again.
set -e
cd "$(dirname "$0")"
# Apple's small command line tools are enough, and unlike Xcode they don't stop to ask about a license
[ -d /Library/Developer/CommandLineTools ] && export DEVELOPER_DIR=/Library/Developer/CommandLineTools
app="${1:-../../data/helper.noindex/Vector Texts.app}"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp Info.plist "$app/Contents/Info.plist"
cp ../Vector.icns "$app/Contents/Resources/Vector.icns"
clang -O2 -Wall -fobjc-arc -framework Cocoa -framework ServiceManagement -lsqlite3 -o "$app/Contents/MacOS/Vector Texts" main.m
codesign --force --sign - "$app"
echo "Built $app"
