#!/bin/bash
# For the main thread, in an exclusive compile slot. NOT run by group D.
# CPU and offline compilers only: no GPU, cargo or device. Writes this folder only.
#   python3 -Bu tools/slot.py d2check bash jobs/D/r2/check.sh          (from M)
#   add "cpu", "native", "route" or "pool" to run only those parts
set -uo pipefail
cd "$(dirname "$0")" && mkdir -p tmp || exit 1
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B gen.py --check > tmp/gen.log 2>&1 || { cat tmp/gen.log; exit 1; }
cpu() { python3 -B check/check.py; }
native() { python3 -B check/native.py; }
route() { "$R" --edition=2021 -O --test route.rs -o tmp/route_test && tmp/route_test; }
pool() { python3 -B pool/build.py; }
parts=("$@"); [ $# -gt 0 ] || parts=(cpu native route pool)
for k in "${parts[@]}"; do case $k in cpu|native|route|pool) ;; *) echo "unknown part $k"; exit 2;; esac; done
pids=(); bad=0
for k in "${parts[@]}"; do "$k" > "tmp/$k.log" 2>&1 & pids+=($!); done
for n in "${!parts[@]}"; do
  if wait "${pids[$n]}"; then echo "${parts[$n]} ok"; else echo "${parts[$n]} FAILED, see tmp/${parts[$n]}.log"; tail -15 "tmp/${parts[$n]}.log"; bad=1; fi
done
[ $bad = 0 ] && echo "D/r2 PASS: ${parts[*]}" || exit 1
