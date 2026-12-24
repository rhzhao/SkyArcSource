#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
seq=(seqx{0,1} seqxi{0,1} seqa{0,1} seqb{0,1} seqc{0,1} seqd{0,1} seqwide{0,1} seqhelp{0,1})
for phase in "$@";do
 case "$phase" in
  paired) bash tools/comparisons.sh "${seq[@]}"
   python3 -Bu tools/share.py seqa0 seqa1
   bash jobs/E1/r5b/replay.sh series "${seq[@]}" ;;
  verify) python3 -Bu tools/chronicle.py q1x q2x{0,1} motionx{0,1}
   python3 -Bu tools/screen-fixed.py ;;
  compare) python3 -Bu tools/echo_pairs.py;;
  slots)
   groups=$(python3 -B - <<'PY'
from pathlib import Path
import re,json
runs=[]
for f in Path('logs').glob('*.json'):
 if m:=re.fullmatch(r'([a-z][a-z0-9]*?)(?:r\d+)?-\d+-\w+',f.stem):
  d=json.loads(f.read_text())
  if d.get('complete') and d.get('env',{}).get('MAC_MULTI') and not d.get('overlap'):
   assert (Path('analysis')/(m[1]+'-audit.csv')).exists(),f
   runs.append(m[1])
print(' '.join(sorted(set(runs))))
PY
   )
   python3 -Bu tools/recheck-slots.py $groups ;;
  images) python3 -Bu tools/panel_ledger.py --images ;;
  *) exit 2;;
 esac
done
