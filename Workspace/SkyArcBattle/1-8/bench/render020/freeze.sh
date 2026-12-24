#!/bin/bash
# Assemble a clean, source-only snapshot. No shared Cargo products.
set -euo pipefail
X=${Y:?}
[[ "$X" == /Volumes/SkyArcStorage/Diagnostics/* && ! -e "$X/frozen" ]]
mkdir "$X/frozen"
for item in bench/render020/proxy/metal bench/render020/proxy/oracle maps/02-Kovik-v5 crates apps fixtures vendor graphics/src graphics/assets graphics/shaders graphics/Cargo.toml graphics/native_shaders.rs graphics/build.rs platform/Apple/FlightLab/Assets.xcassets platform/Apple/build-native.sh Cargo.toml Cargo.lock tools reports/apple163/poses.txt reports/apple163/extra.txt; do
  mkdir -p "$X/frozen/$(dirname "$item")"
  cp -cR "$item" "$X/frozen/$item"
done
(cd "$X/frozen"; find . -type f | LC_ALL=C sort | while read -r f; do echo "$f"; done | tr '\n' '\0' | xargs -0 shasum -a256) > "$X/frozen.sha256"
shasum -a256 -c "$X/frozen.sha256" > "$X/source-check.log"
