#!/bin/bash
set -euo pipefail
v="$1"
cd "$E/src$v"
export SKYARC_NATIVE_OUT="$E/Build$v"
for k in ios mac; do
  bash platform/Apple/build-native.sh "$k" > "$E/$k$v.log" 2>&1 || { tail -35 "$E/$k$v.log"; exit 1; }
  tail -1 "$E/$k$v.log"
done
