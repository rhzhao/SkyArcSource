import numpy as np
from n575 import *
def run(runF,s,r0,r1,wrun=None):
    a0,a1=img(runF,s,r0),img(runF,s,r1); d=(a0!=a1).any(2)
    Z=np.fromfile(f'{M}{runF}/data/{s}-{r0:04d}-mainZ.bin',np.float32).reshape(H,W)
    qh,qw=H//2*2,W//2*2
    z=Z[:qh,:qw].astype(np.float64)
    q=z.reshape(qh//2,2,qw//2,2).transpose(0,2,1,3).reshape(qh//2,qw//2,4)
    res=np.abs(q[...,0]+q[...,3]-q[...,1]-q[...,2]); ulp=np.spacing(np.abs(q).max(-1).astype(np.float32)).astype(np.float64)
    planar=(res<=3*ulp)&(q.min(-1)>0); sky=q.max(-1)==0
    up=lambda x:np.repeat(np.repeat(x,2,0),2,1)
    P,S=up(planar),up(sky); D=d[:qh,:qw]
    A=aux(wrun or 'n62-N',s,0); h=(A['key']!=0)[:qh,:qw]
    U=(A['key']&0xffffff)[:qh,:qw]; u=U.reshape(qh//2,2,qw//2,2).transpose(0,2,1,3).reshape(qh//2,qw//2,4)
    one=up((u==u[...,:1]).all(-1))
    print(s,'calib facade: single-tri quads flagged planar',P[h&one].mean(),' multi-tri flagged planar',P[h&~one].mean())
    for n,m in (('facade',h),('other',~h&~S)):
        print('  ',n,'all px planar frac',round(P[m].mean(),4),'| diff px',int((D&m).sum()),'planar',int((D&m&P).sum()))
        if n=='other':
            j,i=np.nonzero(D&m&P); print('   planar other:',[(int(a),int(b),a0[b,a,:3].tolist(),a1[b,a,:3].tolist()) for a,b in list(zip(i,j))[:12]])
run('n61-F','575',0,1)
