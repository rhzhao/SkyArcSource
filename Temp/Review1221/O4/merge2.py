import numpy as np, sys
from n575 import *
def an(run,s,r):
    A=aux(run,s,r); k=A['key']; h=k!=0; q=k&0xffffff; pg=q>>19; tri=(q&0x7ffff).astype(np.int64)
    p=A['p'].astype(np.float64)
    Wq,Hq=W//2*2,H//2*2
    sl=lambda a:a[:Hq,:Wq]
    P32=sl(A['p']); p=sl(p); q=sl(q); h=sl(h); pg=sl(pg); tri=sl(tri); n=sl(A['n']).astype(np.float64)
    X=np.arange(Wq)^1; Y=np.arange(Hq)^1
    sgx=np.where(np.arange(Wq)%2==0,1,-1)[None,:,None].astype(np.float32); sgy=np.where(np.arange(Hq)%2==0,1,-1)[:,None,None].astype(np.float32)
    # true plane normal per triangle from fully interior quads
    for nm,dd,nb in (('x',sl(A['ddx']),(slice(None),X)),('y',sl(A['ddy']),(Y,slice(None)))):
        sg=sgx if nm=='x' else sgy
        nd=(P32[nb]-P32)*sg
        c=h&h[nb]&(q[nb]!=q)&(pg[nb]==pg)
        eq=(dd==nd).all(-1)
        # offset of neighbour point from own derivative-extrapolated: use distance between neighbour point and plane of neighbour? coplanarity by 'local' plane through both normals
        # coplanar test: reference normals from pixels whose own quad is single triangle
        single=(q[:,X]==q)&(q[Y]==q)&(q[Y][:,X]==q)&h
        ref={}
        ids,ix=np.unique(q[single],return_index=True); N=n[single][ix]
        def look(a):
            j=np.searchsorted(ids,a); j=np.minimum(j,len(ids)-1); ok=ids[j]==a; return ok,N[j]
        ok1,n1=look(q[c]); ok2,n2=look(q[nb][c]); g=ok1&ok2
        cosang=np.abs((n1*n2).sum(-1)); dist=np.abs(((p[nb][c]-p[c])*n1).sum(-1)); gap=np.linalg.norm(p[nb][c]-p[c],axis=-1)
        e=eq[c]; pair=(tri[c]//2==tri[nb][c]//2); dt=np.abs(tri[c]-tri[nb][c])
        cop=(cosang>0.9999)&(dist<0.01)
        bent=(cosang<0.99)
        print(s,nm,'known',int(g.sum()),'of',int(c.sum()))
        for t,m in (('coplanar',g&cop),('coplanar&|dt|<=1',g&cop&(dt<=1)),('coplanar&|dt|>1',g&cop&(dt>1)),('bent>8deg',g&bent),('bent&|dt|<=2',g&bent&(dt<=2)),('offset plane',g&~cop&~bent)):
            print('   ',t,int(m.sum()),'merged',round(float(e[m].mean()),4) if m.any() else None, int(e[m].sum()))
        m=g&e
        print('    |dt| of merged:',np.unique(np.minimum(dt[e],20),return_counts=True))
for s in ('325','575'): an('n62-N',s,0)
