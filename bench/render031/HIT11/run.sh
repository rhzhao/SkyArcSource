#!/bin/bash
# HIT11 · main-thread command sheet (Mac only, strictly serial). Not run by the sub-agent.
# Usage: bash run.sh <step>   steps: copy build on off cmp desk sum
set -euo pipefail
V=/Volumes/SkyArcStorage
D=$V/Diagnostics/Metal217 K=$V/Workspace/SkyArcEngine/bench/render031
J=$D/jobs/HIT11 R=${HIT11_ROOT:-hit11a}
export TMPDIR=$J/tmp
cd "$K"
TEST=(apple::scene::dyn_world::rebuild::dyn_world_rebuild --ignored --nocapture --exact --test-threads=1)
base_env() {
  unset SKYARC_MOBILE_BUDGET SS07_AUDIT DYN_EXTERNAL_A DYN_REVERSE MAC_FULL DYN_SS_QUICK HIT11 SKYARC_DYN_CASES
  export SS07=1 SKYARC_DYN_NOSAVE=1 DYN_EXTERNAL_A=1 DYN_SS_SRC="$D/proof/AA"
  export SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1
  # Designated building (N11 §3): the same shell for remove (D) and move (E).
  export SKYARC_DYN_PICK_DOME=1822.2971,-2633.6389 SKYARC_DYN_PICK_EAST=1822.2971,-2633.6389
}
one() { # label, extra env...
  local lab=$1; shift
  export SKYARC_DYN_OUT="$J/out/$lab"
  test ! -e "$SKYARC_DYN_OUT"
  mkdir -p "$J/out"
  env "$@" python3 -B serial.py "$D/bin/$R" "${TEST[@]}" > "$J/$lab.log" 2>&1 || test -e "$SKYARC_DYN_OUT/failures.txt"
  echo "== $lab"; cat "$SKYARC_DYN_OUT/failures.txt"
}
case ${1:?step} in
copy)  cp -cR "$D/isolateA" "$D/$R" && python3 -B "$K/HIT11/patch.py" "$D/$R" | tee "$J/apply-$R.txt" ;;
build) python3 -B serial.py bash build.sh "$R" "$R" > "$D/logs/build-$R" 2>&1 ;;
on)    base_env; one q1-restricted-on HIT11=1 SKYARC_MOBILE_BUDGET=1 ;;
off)   base_env; one q1-restricted-off SKYARC_MOBILE_BUDGET=1 ;;   # same binary, switch off = original path
cmp)   # frames and pixel pairs must not depend on the switch; HIT11 files only in "on"
  cmp "$J/out/q1-restricted-on/frames.csv" "$J/out/q1-restricted-off/frames.csv"
  cmp "$J/out/q1-restricted-on/pairs.csv" "$J/out/q1-restricted-off/pairs.csv"
  test ! -e "$J/out/q1-restricted-off/hit11-probes.csv" && echo "switch-off identical, no HIT11 output" ;;
desk)  base_env; one q1-desk-on HIT11=1 ;;
sum)   for o in "$J"/out/*/; do echo "== $o"; cat "$o/hit11-summary.csv" 2>/dev/null; grep -h 'positive_refl_sun\|outside\|unmatched\|recheck' "$o/hit11-sets.csv" 2>/dev/null; grep -c ',FAIL,' "$o/hit11-probes.csv" 2>/dev/null || true; done ;;
*) echo "unknown step" >&2; exit 2 ;;
esac
