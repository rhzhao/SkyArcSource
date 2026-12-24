import os,csv,sys,statistics as st
from pathlib import Path
from collections import Counter
h=Path(os.environ['H'])/'msl'
for group in sys.argv[1:]:
    f=h/group/'diff.csv'
    if f.exists():
        rows=list(csv.DictReader(f.open()))
        for a in sorted(set(r['arm'] for r in rows)):
            v=[x for x in rows if x['arm']==a];print(group,a,len(v),sum(int(x['changed'])>0 for x in v),sum(int(x['changed']) for x in v),sum(int(x['gt8']) for x in v),max(int(x['peak']) for x in v),max(v,key=lambda x:int(x['peak']))['file'])
    else:
        rows=list(csv.DictReader((h/group/'out/summary.csv').open()))
        for a in sorted(set(r['pair'] for r in rows)):
            v=[x for x in rows if x['pair']==a];print(group,a,len(v),[round(float(x['median_gain_ms']),3) if x['median_gain_ms'] else None for x in v],Counter(','.join(x.values()).split(',')[-1].split(';')[0] for x in v))
