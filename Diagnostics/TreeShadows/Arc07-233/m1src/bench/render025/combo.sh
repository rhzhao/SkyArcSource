#!/bin/bash
set -eu
cd "$(dirname "$0")"
export EXE=replay3
ids=09,10,11,23,24,25,27
python3 -B run.py AA:time:2:09,11,23,25,27:terrain Terrain:time:2:$ids Both:time:2:$ids Both:photo:2:$(jot -w '%02d' -s , 56 1) Both:motion:2:10,24 Both:weather:2:24 SEA:photo:2:01,10,15,24,27,38,52:recheck
