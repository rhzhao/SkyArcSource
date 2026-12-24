#!/bin/bash
set -eu
cd "$(dirname "$0")"
export EXE=replay3
python3 -B run.py M03ctrl:time:2:09,11,27 M03half:photo:2:09,11,23,25,27,37,51 M03half:time:2:09,11 M03mix:time:2:09,11,27 SEA:photo:2:06,10,20,24,38,52 SEA:stages:2:10,24
