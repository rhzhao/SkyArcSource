#!/bin/bash
set -eu
export SKYARC_STOCK=1
cd "$K"
for q in 1 2;do
  ids=27,20,21,13,06,07,15,01,24,10,49
  python3 -B run.py "BBXvsXMixBelow:photo:$q:$ids:sky4"
  python3 -B - "$D/stock/run/BBXvsXMixBelow-photo-$q-sky4/diff.csv" <<'PY'
import csv,sys
r=list(csv.DictReader(open(sys.argv[1])))
print('pixels',len(r),sum(int(x['n']) for x in r),max(int(x['peak']) for x in r))
assert sum(int(x['gt8']) for x in r)==0
PY
  for pair in BBXvsXMixBelow MixBelowXvsXBB;do python3 -B run.py "$pair:time:$q:27,20,21,13,06,07:sky4";done
done
