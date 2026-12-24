#!/bin/bash
set -eu
export SKYARC_STOCK=1
cd "$K"
python3 -B run.py BBXvsXMixM2:photo:2:27,20,21,06,07,13,35,49:fp16
python3 -B run.py BBXvsXMixM2:time:2:27,20,21:fp16
python3 -Bu stock_flights.py takeout
