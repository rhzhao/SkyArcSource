#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
old=archive/pre-r3
if [[ ! -e "$old" ]];then
 mkdir "$old"
 cp tools/{cd_ops.py,extra.py,inspect3.py} "$old/"
 (cd "$old"; shasum -a 256 *.py >SHA256SUMS)
fi
(cd "$old"; shasum -a 256 -c SHA256SUMS)
cmp "$old/cd_ops.py" jobs/D/r3/cd_ops.old.py
if cmp -s "$old/extra.py" tools/extra.py;then
 cmp tools/inspect3.py "$old/inspect3.py"
 bash jobs/B/r3/check.sh
 patch -p1 <jobs/B/r3/extra.patch
 patch -p1 <jobs/B/r3/inspect3.patch
fi
if cmp -s "$old/cd_ops.py" tools/cd_ops.py;then
 python3 -B jobs/D/r3/verify.py
 cp jobs/D/r3/cd_ops.py tools/
fi
python3 -B jobs/D/r3/verify.py --installed
PYTHONPATH=$PWD/tools python3 -B - <<'PY'
import extra
for t in ('Wc','Wcn'):
 for b in ('native03','native04'):
  try:extra.config(t,0,b)
  except Exception as err:assert type(err).__name__=="Refused" and "no host is accepted" in str(err), str(err)
  else:raise AssertionError((t,b))
print('All undeclared Wc programs refused')
PY
shasum -a 256 tools/{extra,inspect3,cd_ops}.py
bash tools/verify-private.sh
