#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
name="${1:-gi-pair}"
[[ "$name" =~ ^[a-zA-Z0-9_-]{1,40}$ ]]
B="$D/frames/b220/images"
OUT="$D/images/b220/$name"
mkdir "$OUT"
for sel in 01-GP-d1q1 02-GP-d0q1; do
  dirs=("$B"/ep{AE,GE,AC,GC}/"$sel")
  for x in "${dirs[@]}"; do test -f "$x/complete.json";done
  python3 -B "$D/jobs/MSL/R2/M5/gi220.py" --variant GI --east --out "$OUT/$sel" "${dirs[@]}" || true
  python3 -B - "$OUT/$sel/report.json" <<'PY'
from common import *
x=load(Path(sys.argv[1]))
print(x['status'],x.get('review'),str(x.get('reject'))[:300],str(x.get('error'))[:160])
if 'frames' in x:
 print('shots',len(x['frames']),sum(a['pixels'] for a in x['frames'].values() if 'pixels' in a))
PY
done
