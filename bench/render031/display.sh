#!/bin/bash
set -euo pipefail
cd "$K"
for i in "$@"; do
 IFS=: read -r route period q fps seconds tag <<<"$i"
 args=(--app "$D/bin/pace2" --route "$route" --quality "$q" --window 2853x2007px --fps "$fps" --out "$D/display/$tag" --margin 75)
 if [[ $period != all ]];then args+=(--period "$period");fi
 if [[ $seconds != 0 ]];then args+=(--seconds "$seconds");fi
 python3 -B serial.py python3 -B PACE06/power.py "$D/display/$tag-power.csv" python3 -B PACE06/pace_run.py "${args[@]}" > "$D/logs/d-$tag.txt" 2>&1
 python3 -B - "$D/display/$tag" "$q" <<'PY'
from pathlib import Path
import csv,sys
d=Path(sys.argv[1]);q=int(sys.argv[2])
s=(d/'stderr.log').read_text()
print(d,len(s),s[-130:])
assert 'Arc07' in s and 'hardware RT' in s
t=list(csv.DictReader((d/'pace/flight.csv').open()))
assert all(float(r['present_s'])>0 and int(r['status'])==4 for r in t if float(r['t'])>=0)
assert int(t[-1]['interrupted'])==0
assert set((int(r['w']),int(r['h']),int(r['out_w']),int(r['out_h']),int(r['quality']),int(r['rt']),int(r['fx'])) for r in t)=={(1536,1081,2853,2007,1,1,1) if q==1 else (2853,2007,2853,2007,2,1,0)}
(d/'checked').write_text(str(len(t)))
PY
done
