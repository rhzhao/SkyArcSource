#!/bin/bash
set -euo pipefail
cd "$K"
export U218="$D/duo-now" CARGO_NET_OFFLINE=true
s=$U218/src218
mkdir -p "$U218/build" "$U218/logs"
export SKYARC_NATIVE_OUT="$U218/build" CARGO_TARGET_DIR="$U218/target"
function package_for() {
 case "$1" in
 ios) export SDKROOT="$(xcrun --sdk iphoneos --show-sdk-path)" CARGO_TARGET_AARCH64_APPLE_IOS_LINKER="$(xcrun --sdk iphoneos --find clang)";;
 mac) unset SDKROOT;;
 esac
 (cd "$s"; bash platform/Apple/build-native.sh "$1") > "$U218/logs/$1-$2.log" 2>&1 || { tail -30 "$U218/logs/$1-$2.log";return 1; }
 echo "built $1" 
}
id=$1
test -f "$U218/prepared"
python3 -B DUO218/freeze.py "$id"
for x in mac ios;do package_for "$x" "$id";done
python3 -B DUO218/freeze.py "$id" verify
python3 -B "$U218/check-package.py" MacOSX iPhoneOS > "$U218/logs/pkg-$id.txt"
cat "$U218/logs/pkg-$id.txt"|grep -E '^(MacOSX|iPhoneOS|Embedded)'
for mode in native flight; do
 (cd "$s"; export CARGO_TARGET_DIR="$U218/target/native-$(pwd -P | shasum -a 256 | cut -c1-20)"
  . ./tools/rust-env.sh
  if [[ $mode == native ]];then
    cargo test --locked --offline --release -p sky-arc --no-default-features --features apple-native --lib
  else
    cargo test --locked --offline --release -p sky-sim -p sky-aero -p sky-view -p sky-replay --features sky-sim/arc49,sky-view/arc49
  fi
 ) > "$U218/logs/test-$mode-$id.txt" 2>&1 || { tail -20 "$U218/logs/test-$mode-$id.txt"; exit 1; }
 grep 'test result:' "$U218/logs/test-$mode-$id.txt"|grep -v ' 0 passed'|tail -3
done
python3 -B DUO218/freeze.py "$id" verify
test -e "$U218/maccheck.py"
caffeinate -di python3 -B "$U218/maccheck.py" "tour:1:${id}tour:A" "nora-photos:1:${id}a:A" "nora-photos:1:${id}b:B" "nora-photos:1:${id}c:C" "nora-photos:1:${id}d:A"
python3 -Bu DUO218/sea.py "$id"
python3 -B DUO218/macgate.py "$id"
if [[ -f "$U218/proceed-$id" ]];then
 caffeinate -di bash DUO218/install-first.sh "$id" > "$U218/install-and-first-$id.txt" 2>&1
fi
