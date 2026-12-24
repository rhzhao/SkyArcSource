#!/bin/bash
# Single-motion paired sequences. Five previously sealed repeated references remain the color floor.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
python3 -Bu flight.py 221 aRoofMotion nora-photos A:1:1 A:0:1 --default --motion 534-563
python3 -B quality.py 221 aRoofMotion --base nora01b nora02 nora03 nora04 --compare aRoofMotion
python3 -Bu flight.py 221 fRoofMotion nora-photos F:0:1 F:1:1 --motion 534-563
python3 -B quality.py 221 fRoofMotion --base nora01b nora02 nora03 nora04 --compare fRoofMotion
python3 -B motion221.py aRoofMotion fRoofMotion vsfRoofMotion
