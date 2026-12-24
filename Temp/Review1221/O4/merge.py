import numpy as np, sys
from n575 import *
def an(run,s,r):
    A=aux(run,s,r); k=A['key']; h=k!=0; q=k&0xffffff; pg=q>>19
    p=A['p']; out={}
    Wq,Hq=W//2*2,H//2*2
    p,q,h,pg=p[:Hq,:Wq],q[:Hq,:Wq],h[:Hq,:Wq],pg[:Hq,:Wq]
    ddx,ddy=A['ddx'][:Hq,:Wq],A['ddy'][:Hq,:Wq]
    X=np.arange(Wq)^1; Y=np.arange(Hq)^1
    sgx=np.where(np.arange(Wq)%2==0,1,-1)[None,:,None]; sgy=np.where(np.arange(Hq)%2==0,1,-1)[:,None,None]
    nx=(p[:,X]-p)*sgx; ny=(p[Y]-p)*sgy
    for nm,dd,nd,qq,hh,pp in (('x',ddx,nx,q[:,X],h[:,X],pg[:,X]),('y',ddy,ny,q[Y],h[Y],pg[Y])):
        both=h&hh; same=both&(qq==q); cross=both&(qq!=q)
        eq=(dd==nd).all(-1)
        err=np.linalg.norm(dd-nd,axis=-1)
        # cross pairs, same page vs different page
        far=cross&(np.linalg.norm(nd,axis=-1)>0)
        out[nm]=dict(same=(int(same.sum()),float(eq[same].mean())),cross_same_page=(int((cross&(pp==pg)).sum()),float(eq[cross&(pp==pg)].mean())),
                     cross_diff_page=(int((cross&(pp!=pg)).sum()),float(eq[cross&(pp!=pg)].mean()) if (cross&(pp!=pg)).any() else None))
    return out
for s in ('325','558','575'):
    print(s,an('n62-N',s,0))
