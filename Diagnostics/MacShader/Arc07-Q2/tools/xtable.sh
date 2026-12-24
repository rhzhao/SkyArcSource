#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for period in 0 1;do
 bash tools/read.sh q2xi$period "$period" native03 F XI0 XI XI2 F
 p=q2x$period
 bash tools/read.sh "$p" "$period" x04 XF XB XC XD X1 X2 XN XF
 python3 -B tools/xproof.py "$p"
 python3 -B - "$p" <<'PY'
import subprocess,csv,sys
subprocess.run([sys.executable,'-B','jobs/X/r2/check.py',*['runs/'+r['run'] for r in csv.DictReader(open('analysis/'+sys.argv[1]+'-audit.csv'))]],check=True)
PY
done
