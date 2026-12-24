# ON2 read-only: compare 21.png variants against canonical; no writes except stdout.
import sys, hashlib
from PIL import Image
import numpy as np
R='/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/run/BBXvsXBB-photo-2-'
canon=R+'grid00w/A/21.png'
c=np.asarray(Image.open(canon).convert('RGBA')).astype(int)
for p in ['grid00hot/A','grid01w/A','grid01w/repeatAA','grid01w/B','grid11hot/A']:
    x=np.asarray(Image.open(R+p+'/21.png').convert('RGBA')).astype(int)
    d=np.abs(x-c).max(axis=2); ys,xs=np.nonzero(d)
    print(p, 'n',len(ys),'peak',d.max(), 'bbox', (xs.min(),ys.min(),xs.max(),ys.max()) if len(ys) else None)
    for y,xx in list(zip(ys,xs))[:25]: print('   ',xx,y,c[y,xx][:3].tolist(),x[y,xx][:3].tolist())
