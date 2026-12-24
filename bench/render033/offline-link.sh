#!/bin/bash
# Prove that the post-225 private-failure guard links on both targets. No install or package.
set -euo pipefail
test "$H" = /Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01
cd "$H/work/host-unwind-no-faults"
source ./tools/rust-env.sh
export CARGO_TARGET_DIR="$H/target/native-$(pwd -P | shasum -a 256 | cut -c1-20)"
export CARGO_NET_OFFLINE=true
report="$H/tests/unwind/link-final"
mkdir "$report"
test -f "$H/tests/unwind/no-faults.sha256"
shasum -a 256 -cs "$H/tests/unwind/no-faults.sha256"
{
    rustc -vV
    cargo --version
    xcodebuild -version
    xcrun --sdk iphoneos --show-sdk-version
    xcrun --sdk macosx --show-sdk-version
    shasum -a 256 "$H/tests/unwind/no-faults.sha256"
} > "$report/toolchain.txt"
args=(--offline --release --locked -p sky-arc --no-default-features --features apple-native --bin sky-apple)
link_one(){
  local platform="$1" triple="$2" executable="$3"
  local receipt="$report/$platform"
  shift 3
  {
    echo "source=$PWD"
    echo "target=$triple"
    echo "platform=$platform"
    echo "mode=release binary only – no app, no signing step, no device"
    rustc --target "$triple" --print cfg |grep -E '^(panic=|target_os=|target_arch=)'
    printf '%s ' cargo build "${args[@]}" "$@"
    printf '\n'
    cargo build "${args[@]}" "$@"
    file "$executable"
    xcrun vtool -show-build "$executable"
    otool -L "$executable"
    shasum -a 256 "$executable"
    python3 -B - "$executable" <<'PY'
from pathlib import Path
import sys, mmap
with Path(sys.argv[1]).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
    assert m.find(b"07 isolated whole build unwound") >= 0
    assert m.find(b"S07_TEST injected") == -1
    print("Recovery text present; test-only injection strings absent.")
PY
  } > "$receipt.log" 2>&1
  grep -E '^(panic|target|source|Recovery)|^ *platform |^ *Finished ' "$receipt.log"
}
(
    unset MACOSX_DEPLOYMENT_TARGET
    export IPHONEOS_DEPLOYMENT_TARGET=17.0
    export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)"
    export CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk iphoneos --find clang)"
    link_one iOS aarch64-apple-ios "$CARGO_TARGET_DIR/aarch64-apple-ios/release/sky-apple" --target aarch64-apple-ios
)
(
    unset IPHONEOS_DEPLOYMENT_TARGET
    link_one macOS aarch64-apple-darwin "$CARGO_TARGET_DIR/release/sky-apple"
)
shasum -a 256 -cs "$H/tests/unwind/no-faults.sha256"
