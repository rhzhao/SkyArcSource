from pathlib import Path
import csv, json, os, sys
from collections import Counter
H=Path(os.environ['H'])/'release'
def rows(x):
 with x.open() as f:return list(csv.DictReader(f))
def N(row,keys):
 print(' '.join(str(round(float(row[k]),2)) if '.' in row[k] else row[k] for k in keys.split()))
for key in sys.argv[1:]:
 d=(H/key)
 print(key)
 for r in rows(d/'total.csv'):
  if r['window']=='measured' and (r['subset']=='city' or r['period']=='*') or r['window']=='including-warmup' and r['subset']=='city' and r['period']=='*':
   N(r,'window subset period n fps worst_1s id p95 p99 gt50 gt100 peak_mib min_heat max_heat')
 for r in rows(d/'legs.csv'):
  if r['window']=='measured' and (int(r['id'])-1)%14 in (2,5,6,10,11,13):
   N(r,'id fps worst_1s pose_start worst_stream mach_min mach_max p95 gpu_interval')
 setup=H/('start-'+key)
 if setup.exists():
  r=rows(setup/'first.csv')[0]
  N(r,'window id missing max_cpu_ms p95_encode_ms p95_gpu_interval_ms p95_present_ms max_present_ms')
  meta=json.loads((setup/'setup.json').read_text())
  print('build N D',*(meta[k] for k in ('scene_ms','N_ms','D_ms')))
