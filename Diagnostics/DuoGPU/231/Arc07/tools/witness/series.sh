#!/bin/bash
set -euo pipefail
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07
cd "$D"
export SKYARC_LAB_GATE=F SKYARC_TAP=yes SKYARC_SAVE_DEPTH=yes SKYARC_MOBILE_BUDGET=1 SKYARC_WARM=0 SKYARC_PERIOD=0 SKYARC_READ=1
export TMPDIR="$D/tmp"
unset SKYARC_CONTROL SKYARC_XFULL
case "$1" in
  watch0?-W|watch0?-C|watch0?-F)
   export SKYARC_WITNESS="${1: -1}" SKYARC_POINTS=322,558,610 SKYARC_REPS=1;;
  watch1-F|watch2-W|watch3-C|watch4-W)
   export SKYARC_WITNESS="${1: -1}" SKYARC_POINTS=211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610 SKYARC_REPS=4;;
  *) exit 9;;
esac
test ! -e "maclab/$1"; test ! -e "logs/$1.log"
shasum -a256 -c maclab/witness-lock.sha256 >/dev/null
bash tools/witness/run.sh "$1" >"logs/$1.log" 2>&1 || { tail -20 "logs/$1.log"|cut -c1-262;exit 3; }
grep -F 'test result: ok. 1 passed; 0 failed;' "logs/$1.log"
wc -l "maclab/$1"/{witness,inputs,observed,draws}.csv

