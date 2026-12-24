import numpy as np
from n575 import *
def f(s):
    A=aux('n62-N',s,0); k=A['key']; h=k!=0; q=(k&0xffffff)[h]; n=A['n'][h].astype(np.float64)
    ys,xs=np.nonzero(h)
    o=np.argsort(q,kind='stable'); q=q[o]; n=n[o]; ys=ys[o]; xs=xs[o]
    st=np.r_[0,np.nonzero(np.diff(q))[0]+1,len(q)]
    dev=np.zeros(len(q)); cnt=np.zeros(len(q),int); hh=np.zeros(len(q),int)
    for a,b in zip(st[:-1],st[1:]):
        m=n[a:b]; c=b-a; cnt[a:b]=c; hh[a:b]=min(np.ptp(ys[a:b])+1,np.ptp(xs[a:b])+1)
        if c>=4:
            med=np.median(m,0); 
            L=np.linalg.norm(med)
            if L<.3: dev[a:b]=180; continue
            dev[a:b]=np.degrees(np.arccos(np.clip((m@med)/L,-1,1)))
    big=cnt>=4
    print(s,'facade px',len(q),'in tris>=4px',big.sum(),'nan normals',np.isnan(n).any(1).sum())
    for t in (0.1,1,5,30,90): print('  dev >',t,'deg:',int((dev[big]>t).sum()),round(100*(dev[big]>t).mean(),3),'%')
    for w in (1,2,3,5): 
        m=big&(hh==w); print('  tris with min extent',w,'px:',m.sum(),'dev>5deg',round(100*(dev[m]>5).mean(),2) if m.any() else None,'dev>30',round(100*(dev[m]>30).mean(),2) if m.any() else None)
    fw=A['fp'][h][:,0]; print('  footprint nan',np.isnan(fw).sum(),'max',np.nanmax(fw))
    # axis-aligned check on y component
for s in ('325','575'): f(s)
