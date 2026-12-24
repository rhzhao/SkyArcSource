#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
for period in 0 1;do
 lab=q2c$period
 bash tools/read.sh "$lab" "$period" native03 F C2n C2 C2helpn C2help F
 lab=q2d$period
 bash tools/read.sh "$lab" "$period" native03 F DB0 DB DN0 DN DR0 DR DW F
 python3 -B - "$lab" <<'PY'
import sys,subprocess,csv
from pathlib import Path
lab=sys.argv[1]
runs={x['tag']:Path('runs')/x['run'] for x in csv.DictReader(open('analysis/'+lab+'-audit.csv'))}
with open('analysis/'+lab+'-visible.csv','w') as f:
 subprocess.run([sys.executable,'-B','jobs/D/r2/check/witness.py',runs['F'],runs['DW']],stdout=f,check=True)
PY
done
