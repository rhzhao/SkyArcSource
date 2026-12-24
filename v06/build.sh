#!/bin/bash
set -eu
cd "$(dirname "$0")"
studio=$PWD
cd ../../SkyArcEngine
. tools/rust-env.sh
engine="$CARGO_TARGET_DIR/studio06/release"
cd "$studio"
if [ "${1:-}" != swift ]; then bash prepare.sh; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
app="$tmp/SkyArc Studio 06.app"
mkdir -p "$app/Contents/"{MacOS,Helpers,Resources}
cp -X ../../SkyArcEngine/fixtures/world/Regions04.json .build/graphics/src/sites05.csv "$app/Contents/Resources/"
cp -X Info.plist "$app/Contents/"
swiftc -O main.swift Studio.swift Buildings.swift "$engine/libsky_arc.a" -framework ApplicationServices -framework CoreVideo -framework Carbon -framework Metal -framework QuartzCore -liconv -Xlinker -dead_strip -o "$app/Contents/MacOS/Studio"
cp -X "$engine/sky-arc" "$app/Contents/Helpers/sky-arc"
codesign -fs - "$app/Contents/Helpers/sky-arc"
xattr -dr com.apple.FinderInfo "$app" || true
codesign -fs - "$app"
codesign --verify --deep --strict "$app"
ditto --norsrc "$app" "SkyArc Studio 06.app"
codesign --verify --deep "SkyArc Studio 06.app"
