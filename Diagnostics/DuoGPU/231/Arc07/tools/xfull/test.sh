#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export SKYARC_MOBILE_BUDGET=1 SKYARC_WARM=0 SKYARC_REPS=1 SKYARC_READ=1 SKYARC_PERIOD=0 SKYARC_LAB_GATE=F SKYARC_TAP=yes 
p="$1"
case "$p" in
xfull01) export SKYARC_POINTS=325; variants=(F1 B C D F2 N);;
xfull02) export SKYARC_POINTS=211,325,490,565,610; variants=(F1 D C B F2 N);;
*) exit 3;;
esac
for k in "${variants[@]}"; do
  export SKYARC_XFULL=${k:0:1}
  test ! -e "maclab/$p-$k"
  bash tools/xfull/run.sh "$p-$k" >"logs/$p-$k.log" 2>&1
  grep 'test result: ok' "logs/$p-$k.log"
done
shasum -a256 maclab/$p-*/325-0000.bgra maclab/$p-*/main/325-0000.bgra
