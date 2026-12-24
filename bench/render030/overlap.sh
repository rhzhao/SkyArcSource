#!/bin/bash
set -euo pipefail
cd "$K"
export SKYARC_STOCK=1 EXE=replay
python3 -B overlap.py
# All four combinations occur once in each half. Reversed order is a drift check.
for j in 0 1 2 3 4 5 6 7; do
 arms=(B MixCutG MixCutGL MixCutL MixCutL MixCutGL MixCutG B)
 arm=${arms[$j]}
 if [[ ! -f "$D/stock/nora/$arm-1-1-stages-joint$j/ok" ]];then
 python3 -B nora.py "$arm:1:1:stages:joint$j"
 fi
done
