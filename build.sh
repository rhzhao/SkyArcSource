#!/bin/bash
set -eu
cd "$(dirname "$0")"
studio=$PWD
cd ../SkyArcEngine
. tools/rust-env.sh
cargo build --release --offline --locked -p sky-arc
engine=$CARGO_TARGET_DIR/release
cd "$studio"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
app="$tmp/SkyArcStudio.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Helpers"
mkdir -p "$app/Contents/Resources"
cp -X ../SkyArcEngine/fixtures/world/Regions04.json "$app/Contents/Resources/Regions04.json"
cp -X Info.plist "$app/Contents/"
swiftc -O main.swift ../SkyArcEngine/platform/Apple/FlightLab/Studio.swift "$engine/libsky_arc.a" -framework ApplicationServices -framework CoreVideo -framework Carbon -framework Metal -framework QuartzCore -liconv -Xlinker -dead_strip -o "$app/Contents/MacOS/Studio"
cp -X "$engine/sky-arc" "$app/Contents/Helpers/sky-arc"
xattr -dr com.apple.FinderInfo "$app" || true
codesign -fs - "$app/Contents/Helpers/sky-arc"
codesign -fs - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent --norsrc "$app" SkyArcStudio-Mac-04.zip
ditto --norsrc "$app" SkyArcStudio.app
codesign --verify --deep SkyArcStudio.app
