#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/slot.py native03 bash tools/native3.sh >logs/n3host.log 2>&1 || { tail -25 logs/n3host.log; exit 1; }
tail -5 logs/n3host.log
PYTHONPATH=tools python3 -B -c 'import quiescent as q;q.preclear()'
python3 -Bu tools/safe_negative.py >logs/n3reject.log 2>&1 || { tail -19 logs/n3reject.log;exit 1; }
tail -2 logs/n3reject.log
bash tools/t1.sh
