#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/run3.py t1a F F Pcopy P1B A0 A1 B0 B1 Bm F C1 CH D0 D1 F --binary native03
python3 -Bu tools/run3.py t1b F D1 D0 CH C1 F Bm B1 B0 A1 A0 P1B Pcopy F F --binary native03
python3 -Bu tools/stats.py r1 t1a t1b
python3 -Bu tools/inspect3.py t1a t1b
