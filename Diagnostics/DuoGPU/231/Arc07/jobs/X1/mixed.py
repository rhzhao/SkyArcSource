"""Small CPU control for coexisting F and delayed pixels in the same opaque pass.

Non-participating fragments get a synthetic direct color. This tests ownership,
reverse-depth and interleaving only, not glass, water or RT shading.
"""
import numpy as np
import fixture as f
import x1
def check(s):
    idx=np.arange(len(s['tid']))
    tid=s['tid']
    eligible=(s['tag'][tid]==40)|(s['tag'][tid]==43)
    keys=x1.source_ids(s)
    # Real crop coverage + manufactured prior and later draws, some at ties.
    x,y=s['x'],s['y']
    rows,cols=np.indices((f.H,f.W))
    prior=((rows*3+cols)%17)==0
    later=((rows+cols*5)%23)==0
    z0=np.where(prior,np.float32(.75),np.float32(0.))
    incoming=np.where(prior[:,:,None],np.array([45,1,121,255],np.uint8),np.uint8(0))
    depth=z0.copy()
    record=np.zeros((f.H,f.W,4),np.uint32)
    broken=np.zeros((f.H,f.W),np.uint32)
    direct=incoming.copy()
    count=0
    shades=f.shade(f.attrs(s,idx))
    for i in idx:
        v,u=y[i],x[i]
        if s['z'][i]<depth[v,u]: continue
        depth[v,u]=s['z'][i]
        count+=1
        if eligible[i]:
            record[v,u,0]=keys[tid[i]]
            record[v,u,1:]=s['bc'][i].view(np.uint32)
            broken[v,u]=record[v,u,0]
            direct[v,u]=0
        else:
            record[v,u]=0
            direct[v,u]=shades[i]
    # Isolate candidate depth for the Python diagnostic resolver. The real
    # attachment remains intact and is loaded for all subsequent opaque draws.
    active=record[:,:,0]!=0
    cap=x1.Capture(record,np.where(active,depth,np.float32(0.)),count,x1.Frame())
    resolved,_=x1.resolve(s,cap)
    direct[active]=resolved['rgba'][active]
    # Independently form F oracle from maximum reverse depth and latest row.
    vis=f.vis(s)
    winners=(vis>=0)&(z0<=s['z'][vis])
    reference=incoming.copy()
    reference[winners]=shades[vis[winners]]
    zf=z0.copy()
    zf[winners]=s['z'][vis[winners]]
    assert np.array_equal(zf,depth)
    assert np.array_equal(reference,direct)
    stale=int(np.count_nonzero(broken!=record[:,:,0]))
    assert stale>0
    # Later opaque object tied on purpose: original >= must win.
    zl=zf.copy()
    mark=np.array([5,220,140,255],np.uint8)
    direct[later&(zl>=depth)]=mark
    reference[later]=mark
    assert np.array_equal(direct,reference)
    return dict(input_samples=len(idx),before=int(prior.sum()),after_tied=int(later.sum()),
                selective_final=int(active.sum()),through_depth=count,
                mismatches=0,stale_if_skipping_zero_id=stale)
if __name__=='__main__':
    print(check(f.load()))
