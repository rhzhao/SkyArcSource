#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
# Same first four arms with the identical original binary and fixed camera order.
python3 -Bu tools/run.py q1check F F Pcopy P1B F --period 0 --binary native01 --read
python3 -Bu tools/audit.py q1check
python3 -Bu tools/cross-pixels.py q1b q1check q2a{0,1} q2b{0,1} q2c{0,1} q2d{0,1}
python3 -B - <<'PY'
import csv,pathlib
def hashes(b):
 ans={}
 for r in csv.DictReader(open('analysis/'+b+'-pixels.csv')):
  if r['tag'] not in ('F','Pcopy','P1B'):continue
  k=(r['serial'],r['tag']);v=(r['img_sha'],r['delta_sha'])
  assert ans.setdefault(k,v)==v
 return ans
a,c=hashes('q1b'),hashes('q1check')
assert len(a)==42 and a.keys()==c.keys()
print('complete original and repeat pairs',len(a),'differ',[k for k,v in a.items() if v!=c[k]])
PY
