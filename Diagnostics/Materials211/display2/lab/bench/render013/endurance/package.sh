#!/bin/bash
set -euo pipefail
: "${E:?}" "${R:?}" "${U:?}" "${CARGO_TARGET_DIR:?}"
case "$1" in
release) export SKYARC_NATIVE_OUT="$R/Build188" ;;
verify) export SKYARC_NATIVE_OUT="$E/packaging-check" CARGO_TARGET_DIR="$CARGO_TARGET_DIR/endurance-second" ;;
*) exit 2 ;;
esac
for k in ios mac; do
  bash platform/Apple/build-native.sh "$k" > "$E/$1-$k.log" 2>&1 || { tail -30 "$E/$1-$k.log"; exit 1; }
  tail -1 "$E/$1-$k.log"
done
codesign --verify --deep --strict "$SKYARC_NATIVE_OUT/MacOSX/SkyArc Apple.app"
