import numpy as np, collections, glob, os
from n575 import *
tot=0; non=0; c=collections.Counter()
ex=[]
for run in ('n62-N','n64-N'):
  for s in sorted({os.path.basename(f)[:3] for f in glob.glob(f'{M}{run}/data/*-0000-e.bin')}):
    A=aux(run,s,0); k=A['key']; w=A['w'][...,0]; has=k!=0
    m=w[has]; r=np.rint(m); bad=m!=r
    tot+=m.size; non+=bad.sum()
    for v in m[bad][:2000]: c[round(float(v),4)]+=1
    if bad.any() and len(ex)<20: ex.append((run,s,m[bad][:4].tolist()))
print(tot,non); print(c.most_common(30)); print(ex[:10])
