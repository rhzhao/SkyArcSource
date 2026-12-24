#!/bin/bash
# MAIN THREAD ONLY, in its own compile slot:  bash main.sh <work dir name> <new binary tag>
# Builds through tools/build.sh, runs two CPU unit tests, then eight requests that must be refused.
# Every refusal happens before a Metal device is created, so this uses no GPU.
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
work=$1; tag=$2; J=$M/jobs/X/fix; exe=$M/archive/$tag; out=$J/gate-$tag
test ! -e "$out"
grep -q 'fn xresolve231' "$M/work/$work/graphics/src/apple/pipeline.rs" || { echo "apply.py has not been run on $work"; exit 1; }
bash "$M/tools/build.sh" "$work" "$tag"
mkdir "$out"
cd "$M/work/$work"
clean=(env -i "PATH=$PATH" "HOME=$HOME" "TMPDIR=$M/tmp")
"${clean[@]}" "$exe" apple::pipeline::xresolve231_cases --test-threads 1 --nocapture > "$out/unit.log" 2>&1
grep -q 'test result: ok. 2 passed; 0 failed' "$out/unit.log"
refuse() { # name, expected text, then environment
  local name=$1 want=$2; shift 2
  if "${clean[@]}" SKYARC_EXPERIMENT219=on SKYARC_TEST_ROOT="$out" SKYARC_TEST_ID="$name" SKYARC_POINTS=325 SKYARC_PERIOD=0 \
     SKYARC_REPS=1 SKYARC_TAP=no SKYARC_LAB_GATE=F SKYARC_CONTROL=F "$@" \
     "$exe" apple::review::arc07_research231 --ignored --exact --test-threads 1 --nocapture > "$out/$name.log" 2>&1
  then echo "NOT REFUSED $name"; exit 1; fi
  grep -qF "$want" "$out/$name.log" || { echo "WRONG REASON $name"; tail -8 "$out/$name.log"; exit 1; }
  test ! -e "$out/$name/switch.csv"
  echo "refused $name"
}
no='SKYARC_X_RESOLVE refused'
refuse d-missing "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=D
refuse d-none    "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=none
refuse d-r2      "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=r2
refuse c-r1      "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=C SKYARC_X_RESOLVE=r1
refuse n-r1      "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=N SKYARC_X_RESOLVE=r1
refuse f-r1      "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=F SKYARC_X_RESOLVE=r1
refuse f-missing "$no" SKYARC_READ=1 SKYARC_WARM=1 SKYARC_XFULL=F
refuse warm-one  'timing needs SKYARC_WARM of at least 2' SKYARC_READ=0 SKYARC_WARM=1 SKYARC_XFULL=D SKYARC_X_RESOLVE=r1
python3 -B "$J/check.py" --selftest
echo "gate ok $tag"
