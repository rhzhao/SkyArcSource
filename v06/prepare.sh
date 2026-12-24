#!/bin/bash
set -eu
cd "$(dirname "$0")"
studio=$PWD
cd ../../SkyArcEngine
. tools/rust-env.sh
dest="$studio/.build"
mkdir -p "$dest/graphics"
cp Cargo.toml Cargo.lock "$dest/"
for f in vendor fixtures apps crates; do ln -sfn "$PWD/$f" "$dest/$f"; done
for f in shaders assets; do ln -sfn "$PWD/graphics/$f" "$dest/graphics/$f"; done
cp graphics/Cargo.toml "$dest/graphics/"
cp -R graphics/src "$dest/graphics/"
cd "$studio"
python3 catalog.py
python3 integrate.py
cd "$dest"
export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/studio06"
export CARGO_PROFILE_RELEASE_STRIP=none
cargo build --offline --locked --release -p sky-arc
