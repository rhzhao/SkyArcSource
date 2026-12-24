import numpy as np, sys
from PIL import Image
M='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/'
def img(run,s,r): 
    a=np.fromfile(f'{M}{run}/main/{s}-{r:04d}.bgra',np.uint8); return a.reshape(1081,1536,4)[:,:,[2,1,0,3]].astype(int)
a=[img('n61-F',575,r) for r in range(4)]
print([ (a[0]!=a[r]).any(2).sum() for r in range(4)], (a[1]!=a[2]).any(2).sum())
o=[img('obs1-F',575,r) for r in range(4)]
print('obs1 vs n61', [(o[0]!=a[r]).any(2).sum() for r in range(4)])
d=(a[0]!=a[1]).any(2); y,x=np.nonzero(d)
print('bbox',x.min(),x.max(),y.min(),y.max())
for T in (16,32,64):
    c={}
    for i,j in zip(x//T,y//T): c[(i,j)]=c.get((i,j),0)+1
    print(T,len(c),sorted(c.items(),key=lambda k:-k[1])[:12])
pk=np.abs(a[0]-a[1])[...,:3].max(2)
D=np.fromfile(f'{M}n61-F/data/575-0000-mainZ.bin',np.float32).reshape(1081,1536)
D1=np.fromfile(f'{M}n61-F/data/575-0001-mainZ.bin',np.float32).reshape(1081,1536)
print('Z same',(D.view(np.uint32)==D1.view(np.uint32)).all())
rows=sorted(zip(pk[d],x,y),reverse=True)
for p,i,j in rows[:60]: print(p,i,j,a[0][j,i,:3],a[1][j,i,:3],D[j,i])
Image.fromarray(a[1][...,:3].astype(np.uint8)).save('575-r1.png')
v=a[1][...,:3].astype(np.uint8).copy()//2
for i,j in zip(x,y):
    v[max(0,j-2):j+3,max(0,i-2):i+3]=[255,0,0] if pk[j,i]>=32 else [255,255,0]
Image.fromarray(v).save('575-mark.png')
