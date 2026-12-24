#!/bin/bash
set -euo pipefail
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
python3 -B tools/thermal-gate-test.py
for f in screen-series helper-bracket solorecheck comparisons final-mac-checks; do bash -n tools/$f.sh;done
python3 -B - <<'PY'
import csv,collections,json,hashlib,itertools
from pathlib import Path
p=Path('analysis')
def rows(name):
 with(p/name).open()as f:return list(csv.DictReader(f))
a=rows('run-verification.csv');x=rows('echo-pairs.csv')
print(len(a),len(x),collections.Counter(r['role'] for r in a))
assert len(x)==sum(r['bracket_ok']=='1'for r in a)
assert all(r['classified']=='1'for r in a)
b={n:json.loads((p/'for-r3'/(n+'.json')).read_text()) for n in {t['name']for t in a}}
print('open by key',collections.Counter(v[:45]for r in b.values() for v in r['unproven']).most_common(10))
print('all original control exclusions',len(rows('for-r3/issues.csv')))
assert {r['name'] for r in rows('for-r3/issues.csv')} <= {t['name'] for t in a if t['role']=='control'}
for f in ['run-verification.csv','echo-pairs.csv','all-trials.csv','fixed-roles.csv']:
 dst=Path('archive/neon-r3')/('fixed-'+f); data=(p/f).read_bytes()
 if not dst.exists():dst.write_bytes(data)
 assert dst.read_bytes()==data
PY
