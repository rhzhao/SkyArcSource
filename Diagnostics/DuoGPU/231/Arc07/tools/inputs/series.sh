#!/bin/bash
set -euo pipefail
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07
cd "$D"
export TMPDIR="$D/tmp" SKYARC_MOBILE_BUDGET=1 SKYARC_WARM=0 SKYARC_READ=1 SKYARC_PERIOD=0 SKYARC_LAB_GATE=F SKYARC_TAP=yes
unset SKYARC_XFULL SKYARC_CONTROL
case "$1" in
  i01|i02) export SKYARC_REPS=4 SKYARC_POINTS=296,314,322,325,333,523,524,530,534,550,558,565;;
  i03|i04) export SKYARC_REPS=1 SKYARC_POINTS="$(python3 -Bc 'print(",".join(map(str,[211,*range(289,349),490,*range(520,580),610])))')";;
  *) exit 23;;
esac
case "$1" in
 i01|i03) export SKYARC_SAVE_DEPTH=no ;;
 i02|i04) export SKYARC_SAVE_DEPTH=yes ;;
 *) exit 24 ;;
esac
test ! -e maclab/"$1"
test ! -e logs/"$1".log
shasum -a 256 -c maclab/inputs-lock.sha256 > /dev/null
bash tools/inputs/run.sh "$1" >logs/"$1".log 2>&1 || { tail -20 logs/"$1".log|cut -c1-200; exit 4; }
grep -q 'test result: ok. 1 passed; 0 failed;' logs/"$1".log
wc -l maclab/"$1"/{inputs,observed,draws}.csv
head -2 maclab/"$1"/fixed.txt
