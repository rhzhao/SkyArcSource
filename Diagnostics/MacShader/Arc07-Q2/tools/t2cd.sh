#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
for period in 0 1;do
 p=t2c$period
 bash tools/timing.sh "$p" "$period" native03 F F C2n C2 F C2helpn C2help F
 python3 -Bu tools/contrast.py "$p" "${p}up,${p}down" C2n:C2 C2helpn:C2help
 p=t2d$period
 bash tools/timing.sh "$p" "$period" native03 F F DB0 DB F DR0 DR F DN0 DN F
 python3 -Bu tools/contrast.py "$p" "${p}up,${p}down" DB0:DB DR0:DR DN0:DN
done
