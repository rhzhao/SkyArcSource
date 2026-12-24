#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" != "--source" ] && [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] && [ -x bin/sky-replay-macos-arm64 ]; then
    bin/sky-replay-macos-arm64
else
    . ./tools/rust-env.sh
    cargo build --release --offline --locked -p sky-replay
    "$CARGO_TARGET_DIR/release/sky-replay"
fi
python3 tools/compare.py
printf '\n%s\n' "$PWD/reports/index.html"
