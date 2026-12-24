#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for period in 0 1;do
 p=t2xi$period
 bash tools/timing.sh "$p" "$period" native03 F F XI0 XI XI2 F
 python3 -B tools/contrast.py "$p" "${p}up,${p}down" XI0:XI XI0:XI2 XI:XI2
 p=t2x$period
 bash tools/timing.sh "$p" "$period" x04 XF XF XB XC XF XD X1 X2 XF
 python3 -B tools/xproof.py "${p}up" "${p}down"
 python3 -B tools/contrast.py "$p" "${p}up,${p}down" XD:X1 XD:X2 X1:X2 XB:XC
 python3 -B - "$p" <<'PY'
import subprocess,csv,sys
subprocess.run([sys.executable,'-B','jobs/X/r2/check.py',*['runs/'+r['run'] for k in ('up','down') for r in csv.DictReader(open('analysis/'+sys.argv[1]+k+'-audit.csv'))]],check=True)
PY
done
