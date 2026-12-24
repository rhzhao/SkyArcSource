#!/bin/bash
# Isolated reflection masks host. No changes in production.
set -euo pipefail
P="$D/stock"
test ! -e "$P/hostcbd" && test ! -e "$P/replay6" || exit 70
cp -cR "$P/lab" "$P/hostcbd"
cd "$P/hostcbd"
python3 -B "$K/cbd_host.py"
export CARGO_TARGET_DIR="$P/target"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$P/replay6-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$P/replay6-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$P/replay6"
