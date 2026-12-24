#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/slot.py x01fix bash jobs/X/fix/main.sh x1fix x01fix
python3 -Bu tools/run.py q1x XF XB XC XD X1 XN XF --binary x01fix --read --taps
python3 -Bu tools/audit.py q1x
python3 -Bu jobs/X/fix/check.py $(python3 -B -c 'from pathlib import Path; print(*[str(x.parent) for x in Path("runs").glob("q1x*/run_meta.json")])')
python3 -Bu tools/run.py t1x XF XB XC XD X1 XF X1 XD XC XB XF --binary x01fix
python3 -Bu jobs/X/fix/check.py $(python3 -B -c 'from pathlib import Path; print(*[str(x.parent) for x in Path("runs").glob("t1x*/run_meta.json")])')
python3 -Bu tools/stats.py r1x t1x
