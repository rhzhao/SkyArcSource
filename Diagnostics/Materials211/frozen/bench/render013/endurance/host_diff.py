import csv,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
totals={}
with (root/'changes.csv').open('w') as f:
    w=csv.writer(f)
    w.writerow('id sample slot arm pixels peak'.split())
    for p in sorted((root/'1-A').glob('*.bgra')):
        a=np.fromfile(p,'u1').astype('i2').reshape(-1,4)
        assert len(a)==1536*1081
        for d in sorted(root.glob('[0-8]-?')):
            if d.name=='1-A':continue
            b=np.fromfile(d/p.name,'u1').reshape(-1,4)
            delta=abs(a[:,:3]-b[:,:3]).max(axis=1)
            count=int((delta>0).sum())
            w.writerow([*p.stem.split('-'),*d.name.split('-'),count,int(delta.max())])
            totals[d.name]=totals.get(d.name,0)+count
assert len(list((root/'1-A').glob('*.bgra')))==35 and len(totals)==8
print(totals)
