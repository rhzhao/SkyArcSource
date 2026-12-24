#!/bin/bash
set -eu
cd "$(dirname "$0")"
export EXE=replay5
ids=06,09,10,11,20,23,24,25,27,28
python3 -B run.py Checked:photo:2:$(jot -w '%02d' -s , 56 1) Checked:motion:2:09,10,23,24 Checked:weather:2:10,24 SEA:motion:2:10,24:clear SEA:weather:2:10,24:clear AA:time:2:$ids:check Checked:time:2:$ids SEA:time:2:06,10,20,24:check M03stable:time:2:09,10,11,23,24,25,27
