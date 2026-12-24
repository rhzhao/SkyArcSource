#!/bin/bash
# Assemble a clean, source-only snapshot. No shared Cargo products.
set -euo pipefail
: "${X:?}" "${E:?}"
[[ "$X" == /Volumes/SkyArcStorage/Diagnostics/* && ! -e "$X/frozen" ]]
shasum -a256 -c "$E/188.sha256" > "$X/source-check.log"
mkdir "$X/frozen"
for item in maps/02-Kovik-v5 crates apps fixtures vendor graphics/src graphics/assets graphics/shaders graphics/Cargo.toml graphics/native_shaders.rs graphics/build.rs platform/Apple/FlightLab/Assets.xcassets platform/Apple/build-native.sh Cargo.toml Cargo.lock tools reports/apple163/poses.txt reports/apple163/extra.txt; do
  mkdir -p "$X/frozen/$(dirname "$item")"
  cp -cR "$item" "$X/frozen/$item"
done
(cd "$X/frozen"; shasum -a256 -c "$E/188.sha256") > "$X/frozen-check.log"
