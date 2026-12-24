#!/bin/zsh
# Main thread. No GPU, no cargo; step 2 compiles one std-only Rust file (rustc).
#   ./run.sh                                              native03 module, shows the P1-2 gap
#   MAC_PERIOD=/path/to/new/mac_period.rs MODE=fixed ./run.sh     after E1's wiring
cd "${0:A:h}" || exit 1
M=${PWD:h:h:h}; mkdir -p out tmp; export TMPDIR=$PWD/tmp
F=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F
P=${MAC_PERIOD:-$M/work/host3/graphics/src/apple/mac_period.rs}; MODE=${MODE:-old}
shasum -a 256 -c SHA256SUMS > tmp/sha.log || { cat tmp/sha.log; exit 1 }
python3 -B colour.py q2a1 q2p1 > out/colour.log & C=$!          # independent of the other two
python3 -B period_check.py > out/period.log; a=$?; tail -1 out/period.log
sed "s|@MAC_PERIOD@|$P|" host_gap.rs > tmp/host_gap.rs &&
  rustc --edition=2021 -O tmp/host_gap.rs -o tmp/host_gap && tmp/host_gap $F ../r2/H tmp/neg $MODE > out/host_gap-$MODE.log; b=$?
cat out/host_gap-$MODE.log
wait $C; c=$?; grep -E '^(GAP|direct)' out/colour.log
print "period $a host $b colour $c"; (( a == 0 && b == 0 && c == 0 ))
