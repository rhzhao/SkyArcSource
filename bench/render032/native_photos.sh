#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu flight.py 221 nativeA1 nora-photos A:0:2 A:1:2 --motion 251-280
python3 -Bu flight.py 221 nativeA2 nora-photos A:1:2 A:0:2 --motion 186-215
python3 -Bu flight.py 221 nativeA3 nora-photos A:1:2 A:0:2 --motion 429-458
python3 -Bu flight.py 221 nativeA4 nora-photos A:0:2 A:1:2 --motion 489-518
python3 -Bu flight.py 221 nativeA5 nora-photos A:0:2 A:1:2 --default --motion 534-563
