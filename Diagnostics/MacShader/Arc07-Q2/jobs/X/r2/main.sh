#!/bin/bash
# MAIN THREAD ONLY, in its own compile slot:
#   bash main.sh <new work dir name> <new binary tag>     e.g.  bash main.sh x2 x02
#   bash main.sh offline                                  CPU and AIR checks only, no cargo
# Clones work/x1fix, applies R2, builds through tools/build.sh, runs unit tests and requests that must be refused.
# Every refusal happens before a Metal device is created, so nothing here uses the GPU.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2; J=$M/jobs/X/r2
export TMPDIR=$M/tmp
test "$(stat -f %d "$M")" != "$(stat -f %d /)"          # the image is mounted, not an empty folder
python3 -B "$J/gen.py" --check
if [ "${1:-}" = offline ]; then                          # three independent processes
  mkdir -p "$J/tmp"; pids=()
  python3 -B "$J/cpu.py" 0 > "$J/tmp/cpu-0.log" 2>&1 & pids+=($!)
  python3 -B "$J/cpu.py" 1 > "$J/tmp/cpu-1.log" 2>&1 & pids+=($!)
  python3 -B "$J/air.py"   > "$J/tmp/air.log"   2>&1 & pids+=($!)
  bad=0; for p in "${pids[@]}"; do wait "$p" || bad=1; done
  tail -n 4 "$J"/tmp/{cpu-0,cpu-1,air}.log; exit $bad
fi
work=${1:?work dir name}; tag=${2:?binary tag}; exe=$M/archive/$tag; out=$J/gate-$tag
[[ $work =~ ^[a-z0-9]+$ && $tag =~ ^x[a-z0-9]+$ ]]
test ! -e "$out"; test ! -e "$exe"
# run3.py finds the source folder from the binary name; an unknown name silently means host2
python3 -B - "$M/tools/run3.py" "$tag" "$work" <<'P' || { echo "add '$tag':'$work' to the cwd map in tools/run3.py first"; exit 1; }
import sys; f, t, w = sys.argv[1:]; sys.exit(f"'{t}':'{w}'" not in open(f).read())
P
if [ ! -e "$M/work/$work" ]; then
  cp -cR "$M/work/x1fix" "$M/work/$work"
  python3 -B "$J/apply.py" "$M/work/$work" > "$J/applied-$work.json"
fi
python3 -B - "$J/apply-output.json" "$M/work/$work" <<'P'
import hashlib, json, sys
from pathlib import Path
a = json.load(open(sys.argv[1]))
for n, h in {**a['output'], **a['added'], **a['unchanged']}.items(): assert hashlib.sha256((Path(sys.argv[2])/n).read_bytes()).hexdigest() == h, n
P
bash "$M/tools/build.sh" "$work" "$tag"
mkdir "$out"; cd "$M/work/$work"
clean=(env -i "PATH=$PATH" "HOME=$HOME" "TMPDIR=$M/tmp")
"${clean[@]}" "$exe" apple::pipeline::xresolve231_cases --test-threads 1 --nocapture > "$out/unit.log" 2>&1
grep -q 'test result: ok. 4 passed; 0 failed' "$out/unit.log"
refuse() { # name, expected text, then environment
  local name=$1 want=$2; shift 2
  if "${clean[@]}" SKYARC_EXPERIMENT219=on SKYARC_TEST_ROOT="$out" SKYARC_TEST_ID="$name" SKYARC_POINTS=325 \
     SKYARC_REPS=1 SKYARC_TAP=no SKYARC_LAB_GATE=F SKYARC_CONTROL=F "$@" \
     "$exe" apple::review::arc07_research231 --ignored --exact --test-threads 1 --nocapture > "$out/$name.log" 2>&1
  then echo "NOT REFUSED $name"; exit 1; fi
  grep -qF "$want" "$out/$name.log" || { echo "WRONG REASON $name"; tail -8 "$out/$name.log"; exit 1; }
  test ! -e "$out/$name/switch.csv"
  echo "refused $name"
}
no='SKYARC_X_RESOLVE refused'
for p in 0 1; do
  a=(SKYARC_PERIOD=$p SKYARC_READ=1 SKYARC_WARM=1)
  refuse $p-d-missing "$no" "${a[@]}" SKYARC_XFULL=D
  refuse $p-d-none    "$no" "${a[@]}" SKYARC_XFULL=D SKYARC_X_RESOLVE=none
  refuse $p-d-r3      "$no" "${a[@]}" SKYARC_XFULL=D SKYARC_X_RESOLVE=r3
  for k in F B C N; do for r in r1 r2; do refuse $p-$k-$r "$no" "${a[@]}" SKYARC_XFULL=$k SKYARC_X_RESOLVE=$r; done; done
  refuse $p-f-missing "$no" "${a[@]}" SKYARC_XFULL=F
  refuse $p-warm-one 'timing needs SKYARC_WARM of at least 2' SKYARC_PERIOD=$p SKYARC_READ=0 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=r2
done
per='SKYARC_PERIOD refused'
refuse period-missing "$per" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=r2
refuse period-two     "$per" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=r2 SKYARC_PERIOD=2
python3 -B "$J/check.py" --selftest
echo "gate ok $tag"
