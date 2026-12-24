"""Verify the two exports against the exact Studio planning document."""
from pathlib import Path
import hashlib, json
import numpy as np
p=Path(__file__).resolve().parent
original=json.loads((p/'Studio.json').read_text())
for name in ['仅保留圈选','保留圈选和地形']:
    q=json.loads((p/(name+'.json')).read_text())
    assert len(q['regions'])==16 and q['selected']==original['selected']
    assert all(q[k]==original[k] for k in ('selected','poly','rotation','tilt','distance','cx','cz','style','density','autoLink'))
    assert q['regions']==[dict(r,requirements='') for r in original['regions']]
    if name=='仅保留圈选':
        assert q['layer']==original['layer'][:3]+[0,0,0] and q['waterCells']==0
    else:
        assert q['layer']==original['layer'] and q['waterCells']==original['waterCells']
    print(name,'·',len(q['regions']),'regions ·',sum(len(r['polygonXZ'])//2 for r in q['regions']),'vertices ·',q['layer'][3],'height samples')
a,b,w=[np.fromfile(p/n,'<f4').reshape(3073,3073) for n in ['base','modern','water']]
layer=np.asarray(original['layer'][6:]).reshape(-1,2)
assert all(np.array_equal(grid.flat[layer[:,0].astype(int)],layer[:,1].astype('<f4')) for grid in [a,b])
assert (a[450:2740,0]>w[450:2740,0]).all()
assert (a[1811:2037,1563:1636]<0).all()
assert 3.86 < np.count_nonzero((b>w)&(a<=w))*0.016**2 < 3.88
c=np.loadtxt(p/'river.csv',delimiter=',',skiprows=1)
assert c.shape==(452,2) and (np.diff(c[:,0])>0).all()
print('river m',round(np.linalg.norm(np.diff(c,axis=0),axis=1).sum()))
print('source sha256',hashlib.sha256((p/'Studio.json').read_bytes()).hexdigest())
