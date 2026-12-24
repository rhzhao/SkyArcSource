#!/bin/bash
# Run from any directory. Optionally set simulator UDIDs for the execution checks.
set -euo pipefail
cd "$(dirname "$0")/../.."
. ./tools/rust-env.sh
unset MACOSX_DEPLOYMENT_TARGET IPHONEOS_DEPLOYMENT_TARGET XROS_DEPLOYMENT_TARGET
mkdir -p "$PWD/.local"
out=$(mktemp -d "$PWD/.local/apple.XXXXXXXX")
echo "Apple tests in $out"
header="$PWD/platform/Apple/include"
lib=()
host() {
    local os=$1 sdk=$2 triple=$3 target=$4 sim=$5
    local archive="$CARGO_TARGET_DIR/${target:+$target/}release/libsky_host.a"
    local platform="$out/$os"
    case "$target" in
        "") MACOSX_DEPLOYMENT_TARGET=13.0 cargo build --release --locked -p sky-host ;;
        *visionos*) XROS_DEPLOYMENT_TARGET=2.0 cargo +nightly build -Z build-std=std,panic_abort --release --locked --target "$target" -p sky-host ;;
        *) IPHONEOS_DEPLOYMENT_TARGET=17.0 cargo build --release --locked --target "$target" -p sky-host ;;
    esac
    lib+=(-library "$archive" -headers "$header")
    xcrun --sdk "$sdk" swiftc -sdk "$(xcrun --sdk "$sdk" --show-sdk-path)" -target "$triple" -O -I "$header" \
        platform/Apple/{Seat,Probe}.swift "$archive" -o "$platform"
    if [ "$os" = mac ]; then
        "$platform" > "$platform.txt"
        cat "$platform.txt"
    elif [ -n "$sim" ]; then
        xcrun simctl spawn "$sim" "$platform" > "$platform.txt"
        cmp "$out/mac.txt" "$platform.txt"
        echo "$os: all four state stream digests agree with macOS"
    fi
}
host mac macosx arm64-apple-macosx13.0 "" ""
host iphone iphoneos arm64-apple-ios17.0 aarch64-apple-ios ""
host iphone-sim iphonesimulator arm64-apple-ios17.0-simulator aarch64-apple-ios-sim "${IOS_SIM:-}"
host vision xros arm64-apple-xros2.0 aarch64-apple-visionos ""
host vision-sim xrsimulator arm64-apple-xros2.0-simulator aarch64-apple-visionos-sim "${VISION_SIM:-}"
xcodebuild -create-xcframework "${lib[@]}" -output "$out/SkyArcHost.xcframework"
cp platform/Apple/Seat.swift "$out/"
(cd "$out" && /usr/bin/zip -q -r SkyArcHost-0.9.1.zip SkyArcHost.xcframework Seat.swift)
echo "Apple library: $out/SkyArcHost-0.9.1.zip"
