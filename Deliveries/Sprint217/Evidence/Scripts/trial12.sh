#!/bin/bash
set -euo pipefail
cd "$K"
export SKYARC_STOCK=1 EXE=replay
python3 -B t12.py
python3 -B nora.py MixT12:1:1:photo:isolated B:1:1:stages:t120 MixT12:1:1:stages:t121 MixT12:1:1:stages:t122 B:1:1:stages:t123
python3 -B run.py BBXvsXMixT12:photo:2:01,06,10,15,20,22,24,27,38,52:t12
