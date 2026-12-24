#!/bin/bash
set -euo pipefail
export EXE=replay4 SKYARC_STOCK=1
cd "$K"
M217_FX11_PAIR=22 python3 -B run.py BBXvsXBB:photo:2:24,10,23,09,27,21,20,28:gate22
for mask in 00 01 10 11; do
 M217_FX11_PAIR="$mask" python3 -B run.py "BBXvsXBB:time:2:24,10,23,09,27,21,20,28:gate$mask"
done
