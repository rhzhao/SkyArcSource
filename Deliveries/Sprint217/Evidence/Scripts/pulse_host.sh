#!/bin/bash
# Isolated shock counter host. No changes in production.
set -euo pipefail
P="$D/stock"
test ! -e "$P/hostshock" && test ! -e "$P/replay5" || exit 70
cp -cR "$P/lab" "$P/hostshock"
cd "$P/hostshock"
python3 -B "$K/pulse_host.py"
export CARGO_TARGET_DIR="$P/target"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$P/replay5-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$P/replay5-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$P/replay5"
