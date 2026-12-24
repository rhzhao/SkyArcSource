#!/bin/zsh
# CPU and offline Metal compile only. No GPU, no cargo. Writes this folder only.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp/air; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
F=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/lab5-fc/graphics/src/apple/bench219/F
python3 -B build.py --check > tmp/build.log
one() { xcrun -sdk macosx metal -c "$1" -o tmp/air/$2.air 2> tmp/air/$2.err
        xcrun -sdk macosx metallib tmp/air/$2.air -o tmp/air/$2.metallib
        xcrun -sdk macosx metal -S -emit-llvm "$1" -o tmp/air/$2.ll 2>/dev/null; }
msl() { local p=(); for l in daylight clear_dusk; do
        one $F/$l.metal $l-F & p+=$!; one $l.metal $l-FB & p+=$!; one null/$l.metal $l-null & p+=$!; done
        for x in $p; do wait $x; done; python3 -B air_check.py > /dev/null; echo "metal ok"; }
sel() { python3 -B pages.py tmp/pages; $R --edition=2021 -O --test route.rs -o tmp/route_test; tmp/route_test | tail -2
        $R --edition=2021 -O route_main.rs -o tmp/route_main; tmp/route_main tmp/pages > route.csv; echo "route ok"; }
q=(); msl > tmp/msl.log 2>&1 & q+=$!
sel > tmp/route.log 2>&1 & q+=$!
python3 -B cpu_check.py 2000 > tmp/cpu.log 2>&1 & q+=$!
python3 -B fastmath_probe.py > fastmath.log 2>&1 & q+=$!
bad=0; for x in $q; do wait $x || bad=1; done
cat tmp/msl.log tmp/route.log fastmath.log; tail -1 tmp/cpu.log
(( bad == 0 )) && echo "R1 PASS" || { echo "R1 FAIL"; exit 1; }
