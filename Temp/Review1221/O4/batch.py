import numpy as np
from parity import pairs
ss=['211','296','314','317','318','322','325','333','490','523','524','530','534','545','550','558','565','575','610']
R=np.concatenate([r for r in (pairs(s) for s in ss) if len(r)])
np.save('pairs_all.npy',R); f=(R[:,4]>=.9).astype(float); p=f.mean(); print(len(R),p)
res=[]
for name,col in (('local',2),('page',1)):
    t=R[:,col].astype(int)
    for N in range(2,1025):
        c=np.bincount(t%N,minlength=N); s=np.bincount(t%N,f,minlength=N); ok=c>=8
        if not ok.any(): continue
        z=(s-c*p)/np.sqrt(np.maximum(c,1)*p*(1-p)); z[~ok]=0; j=z.argmin(); res.append((z[j],name,N,j,c[j],s[j]/c[j]))
res.sort(); print(*res[:12],sep='\n')
# split boundary check, D3
print('split tri',379401/3)
