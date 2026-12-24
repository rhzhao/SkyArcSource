#!/bin/bash
# For the main thread. CPU and offline compilers only: no GPU, cargo or device. Writes jobs/D/fix only.
#   python3 -Bu tools/slot.py d2fix bash jobs/D/fix/check.sh        (from M) = rejudge, build, route
#   bash jobs/D/fix/check.sh rejudge                                text only, compiles nothing
set -uo pipefail
cd "$(dirname "$0")" && mkdir -p tmp || exit 1
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
rejudge() { python3 -B native.py; }
build() { python3 -B ../r2/gen.py --check && python3 -B native.py --build; }
route() {
  "$R" --edition=2021 -O --test route.rs -o tmp/route_test && tmp/route_test &&
  "$R" --edition=2021 -O route_main.rs -o tmp/route_main && tmp/route_main ../../B/r1/tmp/pages > route.csv && python3 -B route_ref.py route.csv
}
parts=("$@"); [ $# -gt 0 ] || parts=(rejudge build route)
for k in "${parts[@]}"; do case $k in rejudge|build|route) ;; *) echo "unknown part $k"; exit 2;; esac; done
pids=(); bad=0
for k in "${parts[@]}"; do "$k" > "tmp/$k.log" 2>&1 & pids+=($!); done
for n in "${!parts[@]}"; do
  if wait "${pids[$n]}"; then echo "${parts[$n]} ok"; else echo "${parts[$n]} FAILED, see tmp/${parts[$n]}.log"; tail -15 "tmp/${parts[$n]}.log"; bad=1; fi
done
[ $bad = 0 ] && echo "D/fix PASS: ${parts[*]}" || exit 1
