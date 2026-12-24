#!/bin/zsh
# For the main thread, when no other compile is running. NOT run by group B.
# CPU and offline compilers only: no GPU, cargo or device. Writes this folder only.
set -euo pipefail
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B build.py --check > tmp/build.log
selector() {
  local p=../r1/tmp/pages
  [[ -f $p/22.i ]] || { p=tmp/pages; python3 -B ../r1/pages.py $p; }
  $R --edition=2021 -O --test route.rs -o tmp/route_test; tmp/route_test
  $R --edition=2021 -O route_main.rs -o tmp/route_main; tmp/route_main $p > route.csv; cat route.csv
}
typeset -A job
python3 -B cpu_check.py > tmp/cpu.log 2>&1 & job[cpu]=$!
python3 -B cpu_check.py 200 --fast > tmp/fast.log 2>&1 & job[fast]=$!
python3 -B native.py > tmp/native.log 2>&1 & job[native]=$!
selector > tmp/route.log 2>&1 & job[route]=$!
bad=0
for k in cpu fast native route; do
  if wait $job[$k]; then echo "$k ok"; else echo "$k FAILED, see tmp/$k.log"; tail -12 tmp/$k.log; bad=1; fi
done
(( bad == 0 )) && echo "B/r2 PASS" || exit 1
