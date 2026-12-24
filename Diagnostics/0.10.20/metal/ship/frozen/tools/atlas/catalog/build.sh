#!/bin/sh
# Run from the SkyArcEngine root. SKYARC_WEB points to the 0.7.4 authoring checkout.
set -eu
. ./tools/rust-env.sh
export SKYARC_WEB="${SKYARC_WEB:-$PWD/../SkyArcWeb}"
mkdir -p .local/catalog reports/096/catalog
base=tools/atlas/catalog
mkdir -p .local/atlas
SKYARC_ATLAS="$PWD/.local/atlas" cargo test --offline --release -p sky-arc --lib world::export_survey -- --ignored --exact
node tools/atlas/pack.mjs
/usr/bin/python3 "$base/native.py"
cargo run --release --offline --manifest-path .local/catalog/extract/Cargo.toml
blender -b graphics/Airport.blend --python-exit-code 1 -P "$base/blend.py"
node "$base/city.mjs"
blender -b --factory-startup --python-exit-code 1 -P graphics/tools/facades.py
python3 graphics/tools/studio_kit.py
node graphics/tools/traffic.mjs
/usr/bin/python3 "$base/pack.py"
cp "$base/app.js" "$base/index.html" reports/096/catalog/
node tools/atlas/build.mjs
/usr/bin/python3 -m http.server 8766 --bind 127.0.0.1 --directory reports/096/catalog >.local/catalog/http.log 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
sleep .4
kill -0 "$server"
node "$base/render.mjs"
