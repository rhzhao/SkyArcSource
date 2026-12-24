from pathlib import Path
import numpy as np,runpy
measure=runpy.run_path('bench/render019/diff.py')['measure']
rng=np.random.default_rng(188)
def refbox(occupied):
    y,x=np.nonzero(occupied.reshape(-1,1536))
    return f"{x.min()},{y.min()},{x.max()},{y.max()}" if len(x) else ''
for n in range(150):
    a,b,z=rng.integers(0,256,size=(3,1536*5,4),dtype='u1')
    k=rng.integers(0,1536*5)
    b[:k]=a[:k]
    if n%3==0: z[:k+175]=b[:k+175]
    if n%5==0: b[:,2]=255
    r=measure(a,z,b)
    x=b.astype('i4')-a
    y=b.astype('i4')-z
    d=np.abs(x)
    over=np.where((x*y)>0,np.minimum(d,np.abs(y)),0)
    assert r['changed']==d.any(1).sum() and r['peak']==d.max() and r['gt8']==(d>8).any(1).sum()
    assert r['outside']==over.any(1).sum() and r['outside_peak']==over.max() and r['outside_gt8']==(over>8).any(1).sum()
    assert r['rgb_changed']==d[:,:3].any(1).sum() and r['alpha_changed']==(d[:,3]>0).sum()
    assert r['box']==refbox(d.any(1)) and r['outside_box']==refbox(over.any(1))
print('Independent pixel comparison (150 seeded batches, 1,152,000 pixels) passed')
