#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
bash tools/comparisons.sh t2e{0,1} t2c{0,1} t2d{0,1}
if python3 -B - <<'PY'
import csv
rows=[r for p in (0,1) for r in csv.DictReader(open(f'analysis/t2c{p}-within.csv')) if r['candidate']=='C2' and r['zone']=='all']
assert len(rows)==2
print([(r['batch'],r['net_gain'],r['cut'],r['pass_positive']) for r in rows])
if any(r['pass_positive']=='0' for r in rows):raise SystemExit(0)
raise SystemExit(17)
PY
then
 bash tools/late-tests.sh split
 bash tools/comparisons.sh t2s{0,1}
else
 rc=$?
 if [ "$rc" != 17 ];then exit "$rc";fi
fi
