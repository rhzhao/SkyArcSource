#!/bin/bash
set -eu
cd "$(dirname "$0")"
export EXE=replay3
python3 -B run.py AA:time:2:06,10,20,24,38,52:sea SEA:time:2:06,10,20,24,38,52 SEA:motion:2:10,24 SEA:weather:2:10,24 SEA:time:2:10,24:repeat
