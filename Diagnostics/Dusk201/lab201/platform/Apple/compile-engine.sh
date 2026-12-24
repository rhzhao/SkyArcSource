#!/bin/bash
# Used by Xcode's build phase and by the command-line application builder.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
. ./tools/rust-env.sh
unset MACOSX_DEPLOYMENT_TARGET IPHONEOS_DEPLOYMENT_TARGET XROS_DEPLOYMENT_TARGET SDKROOT
case "$1" in
    iphoneos) target=ios ;;
    iphonesimulator) target=ios-sim ;;
    xros) target=visionos ;;
    xrsimulator) target=visionos-sim ;;
    *) echo "Unsupported Apple platform $1" >&2;exit 2;;
esac
build=(--locked --release --target "aarch64-apple-$target" -p sky-arc --lib)
if [[ "$target" == vision* ]]; then
    XROS_DEPLOYMENT_TARGET=2.0 cargo +nightly build -Z build-std=std,panic_abort "${build[@]}"
else
    IPHONEOS_DEPLOYMENT_TARGET=17.0 cargo build "${build[@]}"
fi
archive="$CARGO_TARGET_DIR/aarch64-apple-$target/release/libsky_arc.a"
if [ -n "${2:-}" ];then
    if ! cmp -s "$archive" "$2";then cp "$archive" "$2";fi
else
    printf '%s\n' "$archive"
fi
