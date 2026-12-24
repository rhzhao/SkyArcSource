import csv,statistics as stat
from pathlib import Path
p=Path('reports/isolation172')
for suffix in ['matrix','balanced']:
 for mode,keys in [('timing','A_fps X_fps X_minus_A_fps A_p95_ms X_p95_ms A_worst_1s X_worst_1s'),('stages','A_main_f_ms X_main_f_ms X_minus_A_main_f_ms X_minus_A_main_v_ms X_minus_A_mirror_f_ms X_minus_A_gpu_ms')]:
  print(mode,suffix,keys)
  for v in csv.DictReader((p/f'{mode}-{suffix}.csv').open()):
   if v['heat']!='2':continue
   if suffix=='matrix' and not (v['arm'] in ('N','C','D','A','G') and mode=='timing'):continue
   if suffix=='balanced' and v['scene']!='sunlit':continue
   print(v.get('id','  '),v['arm'],v['blocks'],' '.join(f"{float(v[k]):6.2f}" for k in keys.split()),'drift',v.get('max_drift_pct','-'))
