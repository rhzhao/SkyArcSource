#!/bin/bash
set -euo pipefail
export D=/Volumes/SkyArcStorage/Diagnostics/Sprint217
integrator=integrate.py
if [[ ${SKYARC_STOCK:-0} == 1 ]]; then
    D="$D/stock"
    integrator=stock_integrate.py
fi
export TMPDIR=/Volumes/SkyArcStorage/Temp/Sprint217 CARGO_TARGET_DIR="$D/target"
cd "$(dirname "$0")"
[[ ${EXE:-replay} =~ ^replay[0-9]*$ ]]
test ! -e "$D/${EXE:-replay}"
test ! -e "$D/replay.new"
python3 -B "$integrator" "$@"
cd "$D/lab"
. tools/rust-env.sh
cargo test -p sky-arc --locked --offline --release --no-default-features --features apple-native --lib --no-run 2>&1 | tee "$D/${EXE:-replay}-build.log"
exe=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$D/${EXE:-replay}-build.log" | tail -1)
test -x "$exe"
cp -c "$exe" "$D/replay.new"
mv "$D/replay.new" "$D/${EXE:-replay}"
