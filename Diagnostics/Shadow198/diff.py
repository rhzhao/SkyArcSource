import numpy as np,sys,os
from pathlib import Path
a,b=map(Path,sys.argv[1:3])
for p in sorted(a.glob('*.bgra')):
 q=b/p.name
 if not q.exists():continue
 x,y=[np.fromfile(f,np.uint8).reshape(1081,1536,4)[:,:,:3] for f in (p,q)]
 v=abs(x.astype(np.int16)-y).max(2)
 i,j=np.unravel_index(v.argmax(),v.shape)
 if v.max()>0:print(p.stem,(v>0).sum(),(v>8).sum(),v.max(),(j,i))
