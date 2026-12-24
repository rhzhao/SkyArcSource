#!/bin/bash
set -euo pipefail
cd "$K"
export SKYARC_STOCK=1 EXE=replay3
python3 -B lock.py python3 -B terrain_control.py
for key in HeightFoot HeightBand HeightNear; do
  if [[ ! -f "$D/stock/nora/$key-1-1-strip-roof/ok" ]];then
    python3 -B nora.py "$key:1:1:strip:roof"
  fi
done
