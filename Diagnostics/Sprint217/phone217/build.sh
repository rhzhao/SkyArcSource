set -euo pipefail
P="$D/phone217"
cd "$P/src217"
export SKYARC_NATIVE_OUT="$P/build" CARGO_TARGET_DIR="$P/target" CARGO_NET_OFFLINE=true
shasum -a 256 -c "$P/src.sha256" > "$P/verify-$1.log"
./platform/Apple/build-native.sh "$1"
