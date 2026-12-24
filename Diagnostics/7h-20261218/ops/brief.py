from pathlib import Path
import csv,sys,os
root=Path(os.environ['H'])/'results'
for name in sys.argv[1:]:
 path=root/name/'timing'
 with (path/'gate/screen.csv').open() as f:
  for r in csv.DictReader(f):
   if not r['gain_ms'] or not r['mode']=='flight' and r['arm']!='N':continue
   print(r['series'],r['id'],r['arm'],r['n']+'/'+r['aa'],*[round(float(r[k]),2) if r[k] else '-' for k in ('gain_ms','aa_abs_ms','gain_pct','gain_fps','gain_worst')],r['result'])
