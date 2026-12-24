#!/bin/bash
set -euo pipefail
cd "$W"
. ./tools/rust-env.sh
srcid=$(pwd -P | shasum -a 256 | cut -c1-20)
stage=${1:?}; tag=${2:?}
output="$H/logs/$stage-$tag.log"
test ! -e "$output"
do_build(){
  export CARGO_TARGET_DIR="$H/target"
  case "$stage" in
  ios|mac)
    export SKYARC_NATIVE_OUT="$H/packages/$tag"
    bash platform/Apple/build-native.sh "$stage"
    ;;
  check|cpu|checkmac)
    export CARGO_TARGET_DIR="$CARGO_TARGET_DIR/native-$srcid"
    args=(--offline --release --locked -p sky-arc --no-default-features --features apple-native)
    if [[ "$stage" == cpu ]];then
       cargo test "${args[@]}" --lib "${@:3}"
    elif [[ "$stage" == checkmac ]];then cargo check "${args[@]}" --bin sky-apple
    else
       unset MACOSX_DEPLOYMENT_TARGET
       export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)" CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk iphoneos --find clang)" IPHONEOS_DEPLOYMENT_TARGET=17.0
       cargo check "${args[@]}" --bin sky-apple --target aarch64-apple-ios
    fi;;
  *) return 2;;
  esac
}
date
if do_build "$@" > "$output" 2>&1; then tail -5 "$output"; else grep -E '^error|^fatal' "$output" | sort | uniq -c | head -50; tail -5 "$output"; exit 1; fi
date
