#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
cd "$D/work/app"
test "$PWD" = "$D/work/app"
export CARGO_TARGET_DIR="$D/target"
. ./tools/rust-env.sh
node=${2:?node}
out="$D/packages/$node"
log="$D/logs/$node-$1.log"
test ! -e "$log"
export SKYARC_NATIVE_OUT="$out"
srcid=$(pwd -P | shasum -a 256 | cut -c1-20)
build_variant() {
  case $1 in
    ios|mac) bash platform/Apple/build-native.sh "$1";;
    check)
      export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)" CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk iphoneos --find clang)" IPHONEOS_DEPLOYMENT_TARGET=17.0
      export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/native-$srcid"
      cargo check --offline --release --locked -p sky-arc --no-default-features --features apple-native --bin sky-apple --target aarch64-apple-ios;;
    cpu)
      export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/native-$srcid"
      cargo test --locked --offline --release -p sky-arc --no-default-features --features apple-native --lib --no-run || return 1
      cargo test --locked --offline --release -p sky-sim -p sky-aero -p sky-view -p sky-replay --features sky-sim/arc49,sky-view/arc49;;
    *) return 2;;
  esac
}
echo "start $1 $node $(date)"
(build_variant "$1") > "$log" 2>&1 || { tail -55 "$log"; exit 1;}
if grep -q '^error' "$log"; then grep -A12 '^error' "$log" | head -50; exit 1; fi
tail -5 "$log" 
echo "done $1 $node $(date)"
