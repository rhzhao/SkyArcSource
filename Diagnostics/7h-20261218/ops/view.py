import sys,os,csv,re
from pathlib import Path
root=Path(os.environ['H'])
for report in sys.argv[4:]:
 print(report)
 for r in csv.DictReader((root/report/'gate/screen.csv').open()):
    if any(not re.fullmatch(x,r[k]) for x,k in zip(sys.argv[1:4],['series','arm','id'])):continue
    print(*(r[k] for k in 'series id arm heat n aa'.split()),*(round(float(r[k]),2) if r.get(k) else '-' for k in 'aa_abs_ms gain_ms gain_pct gain_main_f_ms gain_mirror_f_ms gain_fps gain_p95 gain_worst'.split()),r['result'])
