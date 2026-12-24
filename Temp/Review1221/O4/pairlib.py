import numpy as np, collections
from n575 import *
Wq,Hq=W//2*2,H//2*2
sl=lambda a:a[:Hq,:Wq]
X=np.arange(Wq)^1; Y=np.arange(Hq)^1
sgx=np.where(np.arange(Wq)%2==0,1,-1)[None,:,None].astype(np.float32); sgy=np.where(np.arange(Hq)%2==0,1,-1)[:,None,None].astype(np.float32)
def load(run,s,r):
    A=aux(run,s,r); return {k:sl(v) for k,v in A.items()}
def nd(A): 
    p=A['p']; return (p[:,X]-p)*sgx,(p[Y]-p)*sgy
def perpair(run,s,r):
    A=load(run,s,r); q=A['key']&0xffffff; h=A['key']!=0; nx,ny=nd(A)
    for nm,dd,n,qq,hh in (('x',A['ddx'],nx,q[:,X],h[:,X]),('y',A['ddy'],ny,q[Y],h[Y])):
        c=h&hh&(q!=qq)&(np.abs((q&0x7ffff).astype(np.int64)-(qq&0x7ffff).astype(np.int64))==1)&((q>>19)==(qq>>19))
        lo=np.minimum(q,qq)[c]; e=(dd==n).all(-1)[c]
        u,inv,cnt=np.unique(lo,return_inverse=True,return_counts=True); s1=np.bincount(inv,e)
        big=cnt>=10; f=s1[big]/cnt[big]
        print(run,s,r,nm,'pairs>=10px',big.sum(),'hist of equal fraction',np.histogram(f,bins=[0,.05,.2,.4,.6,.8,.95,1.0001])[0], 'overall',round(e.mean(),3))
        # magnitude of mismatch in ulps of p
        m=c&~(dd==n).all(-1); err=np.abs(dd-n)[m]; ul=np.spacing(np.abs(A['p'][m])+1e-9); print('    mismatch ulps: pct',np.percentile((err/ul).max(-1),[50,90,99]))
if False: perpair('n62-N','575',0); perpair('n62-N','325',0)
