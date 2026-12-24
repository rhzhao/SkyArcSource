import numpy as np,csv
from pathlib import Path
d=Path('conditions')
r=list(csv.DictReader(open(d/'poses.csv')))
assert len(r)==168
with open('shadow-check.csv','w') as f:
 w=csv.writer(f);w.writerow(['id','frame','gt0','gt8','peak'])
 for a,b in zip(r[::2],r[1::2]):
    assert a['id']==b['id'] and (a['repeat'],b['repeat'])==('0','1')
    x,y=[np.fromfile(d/t['path'],np.uint8).reshape(-1,4)[:,:3] for t in [a,b]]
    diff=np.abs(x.astype(int)-y).max(1)
    row=[a['id'],a['frame'],np.count_nonzero(diff),sum((diff>8).astype(int).tolist()) if diff.max()>8 else 0,diff.max()]
    w.writerow(row)
    if row[2]:print(*row)
