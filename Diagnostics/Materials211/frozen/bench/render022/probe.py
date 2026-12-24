"""Evaluate fine architecture only in the archived geometric probe, no runtime change."""
from pathlib import Path
import sys, numpy as np, subprocess,csv
d,t,exe=map(Path,sys.argv[1:])
t.mkdir()
for name in ['faces','tiles','grid','grid_day']:
    (t/(name+'.bin')).symlink_to(d/(name+'.bin'))
x=np.memmap(d/'unlimited.bin',np.float32,mode='r').reshape(-1,12)
extra=x[(x[:,11]==3)&(x[:,9]==3.5)&np.isin(x[:,10],[43,14,6])]
print('added',len(extra))
with open(t/'opaque.bin','wb') as f:
    np.memmap(d/'priority.bin',np.float32,mode='r').tofile(f)
    extra.tofile(f)
subprocess.run([exe,d/'rays',t/'extra.csv'],cwd=t,check=True)
def data(path):
    a=list(csv.DictReader(path.open()))
    assert len(a)==12744
    return {(r['x'],r['y']):float(r['tri_d']) for r in a}
base,full,test=map(data,[d/'fixed.csv',d/'all.csv',t/'extra.csv'])
assert base.keys()==full.keys()==test.keys()
assert all(full[k]-.001<=test[k]<=base[k]+.001 for k in base)
print('hits',sum(v<1150 for v in test.values()),'still missing',sum(test[k]==1150>full[k] for k in test))
