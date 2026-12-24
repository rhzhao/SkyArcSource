#!/bin/bash
set -euo pipefail
cd "$K"
export SKYARC_STOCK=1 EXE=replay6
test -x "$D/stock/replay6"
for m in MixCBD2 MixCBD2R; do
  if [[ ! -f "$D/stock/nora/$m-1-1-strip-mask/ok" ]];then
    python3 -B nora.py "$m:1:1:strip:mask"
  fi
done
test -f "$D/stock/cbd-mask.csv" || python3 -B lock.py python3 -B cbd_read.py
for m in B MixCutG MixCutL B; do
  j=${j:-0}
  if [[ ! -f "$D/stock/nora/$m-1-1-strip-delta$j/ok" ]]; then
    python3 -B nora.py "$m:1:1:strip:delta$j"
  fi
  j=$((j+1))
done
python3 -B lock.py python3 -B cbd_read.py delta
