#!/bin/bash
set -eu
S=/Volumes/SkyArcStorage
D=$S/Diagnostics/Battle
export TMPDIR=$S/Temp/Battle/core CARGO_TARGET_DIR=$S/Library/SkyArcBattle/target CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=7
cd "$S/Workspace/SkyArcBattle/battle"
. ./tools/rust-env.sh
v=$(plutil -extract CFBundleVersion raw graphics/Info.plist)
test "$v" = "$1"
OUT=$S/Deliveries/SkyArcBattle/Dev-$v
APP="$OUT/SkyArc Battle.app"
cargo build --locked --release -p sky-arc --no-default-features --features dev --bin sky-arc > "$D/core/build-$v.log" 2>&1 || { tail -32 "$D/core/build-$v.log"; exit 1; }
mkdir -p "$APP/Contents/"{MacOS,Resources}
cp -c "$CARGO_TARGET_DIR/release/sky-arc" "$APP/Contents/MacOS/SkyArcMenu"
cp -c "$S/Deliveries/Arc07-Shadows-236/Dev-235/MacOSX/SkyArc Dev.app/Contents/Resources/SkyArc.icns" "$APP/Contents/Resources/SkyArc.icns"
cp graphics/Info.plist "$APP/Contents/Info.plist"
plutil -insert CFBundleIconFile -string SkyArc.icns "$APP/Contents/Info.plist"
plutil -lint "$APP/Contents/Info.plist"
codesign --force -s - "$APP"
codesign --verify --strict "$APP"
echo "$APP"
git rev-parse HEAD > "$D/core/app-$v.txt"
shasum -a 256 "$APP/Contents/MacOS/SkyArcMenu" "$APP/Contents/Info.plist" >> "$D/core/app-$v.txt"
