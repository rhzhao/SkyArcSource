#!/bin/bash
# Assemble a clean, source-only snapshot. No shared Cargo products.
set -euo pipefail
: "${E:?}" "${O:?}"
[[ "$E" == /Volumes/SkyArcStorage/Diagnostics/* && ! -e "$E/frozen" ]]
shasum -a256 -c "$O/185.sha256" > "$E/source-check.log"
mkdir "$E/frozen"
for item in maps/02-Kovik-v5 crates apps fixtures vendor graphics/src graphics/assets graphics/shaders graphics/Cargo.toml graphics/native_shaders.rs graphics/build.rs platform/Apple/FlightLab/Assets.xcassets platform/Apple/build-native.sh Cargo.toml Cargo.lock tools reports/apple163/poses.txt reports/apple163/extra.txt; do
  mkdir -p "$E/frozen/$(dirname "$item")"
  cp -cR "$item" "$E/frozen/$item"
done
(cd "$E/frozen"; shasum -a256 -c "$O/185.sha256") > "$E/frozen-check.log"
