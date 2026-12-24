#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
if [ "$1" = capture ];then
 bash tools/seqx.sh xchecka0 0 x04 326 332 read XF XD X1 XF
 bash tools/seqx.sh xcheckb0 0 x04 326 332 read XF X1 XD XF
 python3 -Bu tools/slot.py XA3 bash tools/recheck329.sh verify
else
 python3 -Bu tools/recheck329.py
 bash jobs/X/repair/main.sh xchecka0 xcheckb0
 python3 -Bu tools/chronicle.py xchecka0 xcheckb0
 python3 -Bu tools/screen-fixed.py
 python3 -Bu tools/echo_pairs.py
 python3 -Bu tools/role-sheet.py final
 python3 -Bu tools/label-roundtrip.py
 python3 -Bu tools/mac-quality-summary.py
 python3 -Bu tools/episode.py
fi
