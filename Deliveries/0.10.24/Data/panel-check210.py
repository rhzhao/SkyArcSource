import csv,os,re
import numpy as np
from pathlib import Path
from PIL import Image
p=Path(os.environ['D'])
d=p/'panel210'
a=[np.fromfile(f,dtype=np.uint8).reshape(1081,1536,4)[:,:,2::-1].astype('int16') for f in sorted(d.glob("*.bgra"))]
assert len(a)==7
lamps=[(int(float(x)),int(float(y))) for x,y in re.findall(r'LAMP (\S+) (\S+)',(p/'panel210.log').read_text())]
assert len(lamps)==3
for j,k in [(0,1),(0,2)]:
 v=(a[j]-a[k]);e=np.abs(v).max(2)
 y,x=np.unravel_index(e.argmax(),e.shape)
 print(j,k, 'pixels',np.count_nonzero(e),'peak',e.max(),'at',x,y,'darker',np.sum(v.sum(2)<0),'lighter',np.sum(v.sum(2)>0))
for j,bb in enumerate(a[3:]):
 print(j+3,lamps,[list(map(int,bb[y-2:y+3,x-2:x+3].mean((0,1)))) for x,y in lamps])
for b in [200,210]:
 im=np.asarray(Image.open(p/f'L{b}/L02.png').convert('RGB'),dtype='float64')
 y=.2126*im[:,:,0]+.7152*im[:,:,1]+.0722*im[:,:,2]
 assert np.isfinite(y).all()
 print('L02',b,'shadow',y[875:910,1220:1300].mean(),'pavement',y[875:910,820:900].mean())
import struct
b=Path("graphics/assets/cabin.mesh").read_bytes()
vertices=np.frombuffer(b,np.float32,offset=24,count=11*struct.unpack_from('<I',b,16)[0]).reshape(-1,11)
for n in range(3):
 points=vertices[(vertices[:,10]==19+n)&(vertices[:,1]>-.2),:3]
 x,y,z=(points.min(0)+points.max(0))*0.5
 c,s=np.cos(.681),np.sin(.681)
 f=1081/(2*.652*max(1,1.64*1081/1536))
 u,v=768+f*x/(-s*y-c*z),540.5-f*(c*y-s*z)/(-s*y-c*z)
 e=a[n+4]-a[3];yy,xx=np.where(np.abs(e).max(2)>0)
 print('Upper',n+1,'projected',round(u,2),round(v,2),'actual bbox',xx.min(),yy.min(),xx.max(),yy.max(),'pixels',len(xx),'peak',e.max(),'mean green delta',e[yy,xx,1].mean())
 assert xx.min()<u<xx.max() and yy.min()<v<yy.max() and (np.abs(xx-u)<16).all() and (np.abs(yy-v)<10).all() and e[yy,xx,1].mean()>0
assert np.array_equal(a[0],a[2]) and (a[0].sum(2)<=a[1].sum(2)).all() and (a[0]!=a[1]).any()
