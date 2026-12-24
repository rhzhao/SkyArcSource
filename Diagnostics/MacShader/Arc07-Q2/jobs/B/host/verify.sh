#!/bin/bash
# Offline check. Starts rustc, so only in the main thread's exclusive slot:
#   python3 -Bu tools/slot.py bhostcheck bash jobs/B/host/verify.sh
# CPU only: no cargo, Metal device or write outside jobs/B/host.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
H="$M/jobs/B/host"
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
cd "$H"; mkdir -p tmp; export TMPDIR="$H/tmp" PYTHONDONTWRITEBYTECODE=1
shasum -a 256 -c SHA256SUMS > tmp/sums.log 2>&1 || { grep -v ': OK' tmp/sums.log; exit 1; }
cmp src/mac_b_route.rs ../r2/route.rs
python3 -B apply_check.py > tmp/apply.log 2>&1 & a=$!
"$R" --edition=2021 -O --test src/mac_clean.rs -o tmp/unit > tmp/unit.log 2>&1 & b=$!
"$R" --edition=2021 -O bench.rs -o tmp/bench > tmp/bench.log 2>&1 & c=$!
wait $a || { tail -12 tmp/apply.log; exit 1; }
wait $b || { tail -30 tmp/unit.log; exit 1; }
wait $c || { tail -30 tmp/bench.log; exit 1; }
tail -1 tmp/apply.log
tmp/unit | tee tmp/unit-run.log | tail -2
grep -q 'test result: ok. 15 passed; 0 failed; 0 ignored' tmp/unit-run.log
P="$M/jobs/B/r1/tmp/pages"
if [ ! -f "$P/22.i" ]; then P="$H/tmp/pages"; python3 -B ../r1/pages.py "$P"; fi
tmp/bench "$P" > selector.csv
python3 -B costs.py --table selector.csv
echo "B/host offline PASS"
