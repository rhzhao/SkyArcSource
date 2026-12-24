#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export TMPDIR=$PWD/tmp SKYARC_MOBILE_BUDGET=1 SKYARC_WARM=0 SKYARC_REPS=1 SKYARC_READ=1 SKYARC_PERIOD=0 SKYARC_LAB_GATE=F SKYARC_TAP=yes SKYARC_POINTS=550
case "$1" in
x550a) labels=(F1 B C D F2 N);;
x550b) labels=(F1 D C B F2);;
x550c) labels=(F1 B C D F2);export SKYARC_POINTS="$(python3 -Bc 'print(",".join(map(str,[211,*range(289,349),490,*range(520,551)])))')";;
*) exit 1;;
esac
for v in "${labels[@]}";do
 export SKYARC_XFULL=${v:0:1}
 n="$1-$v"
 test ! -e "maclab/$n" && test ! -e "logs/$n.log" || exit 2
 bash tools/xfull/run.sh "$n" >"logs/$n.log" 2>&1
 shasum -a256 maclab/"$n"/main/550-0000.bgra
done
