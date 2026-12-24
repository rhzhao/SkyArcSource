#!/bin/bash
set -euo pipefail
top="$Y/ship"
export SKYARC_NATIVE_OUT="$SSD/Applications/SkyArc-Apple/Build192"
[[ ! -e "$SKYARC_NATIVE_OUT" ]]
mkdir "$top/variants"
(
  cd "$top/frozen"
  shasum -a256 -c "$top/frozen.sha256" > "$top/recheck.log"
  id=$(pwd -P | shasum -a256 | cut -c1-20)
  printf '%s\n' "$id" >"$top/source-id"
  for platform in ios mac;do
    bash platform/Apple/build-native.sh "$platform" >"$top/build-$platform.log" 2>&1 || { tail -35 "$top/build-$platform.log"; exit 1; }
  done
  find "$CARGO_TARGET_DIR/native-$id" -name hardware.metal -path '*/out/*' > "$top/compiled"
  [[ $(wc -l < "$top/compiled") -eq 2 ]]
  from=$(dirname "$(head -1 "$top/compiled")")
  while read -r src;do
    for name in hardware daylight night apple;do
      cmp "$from/$name.metal" "$(dirname "$src")/$name.metal"
    done
  done < "$top/compiled"
  cp "$from/hardware.metal" "$top/variants/A.metal"
  cp "$from/daylight.metal" "$top/variants/D.metal"
  cp "$from/night.metal" "$from/apple.metal" "$top/variants/"
  shasum -a256 "$top"/variants/*.metal > "$top/variants.sha256"
)
python3 "$B/package.py" "$SKYARC_NATIVE_OUT" 192 "$top/variants" >"$Y/release-check.txt"
cat "$Y/release-check.txt" "$top/variants.sha256"
