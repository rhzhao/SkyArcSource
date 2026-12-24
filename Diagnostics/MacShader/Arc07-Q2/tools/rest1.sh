#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/run.py q1b AW AP A0 A1 B0 B1 Bm C1 CH D0 D1 F --start 5 --read >logs/q1b-rest.log 2>&1 || { tail -14 logs/q1b-rest.log; exit 1; }
tail -3 logs/q1b-rest.log
python3 -Bu tools/audit.py q1b
