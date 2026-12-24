#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
bash tools/hold2.sh >logs/hold2.log 2>&1 || { tail -18 logs/hold2.log;exit 1; }
tail -10 logs/hold2.log
python3 -Bu tools/slot.py cdcontrols bash tools/checkcd.sh >logs/cdcontrols.log 2>&1 || { tail -14 logs/cdcontrols.log;exit 1; }
tail -8 logs/cdcontrols.log
