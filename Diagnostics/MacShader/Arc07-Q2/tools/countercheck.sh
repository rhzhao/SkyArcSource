#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/chronicle.py q1x
python3 -Bu tools/contrast.py r1 t1a,t1b Pcopy:P1B A0:A1 B0:Bm D0:D1
python3 -Bu tools/e2audit.py q1b q1x t1x t1a t1b
