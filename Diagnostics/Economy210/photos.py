import os,csv,pathlib,numpy as np
from PIL import Image
D=pathlib.Path(os.environ['D'])
R=pathlib.Path(os.environ['R'])
os.chdir(D/'photo')
def get(a,n=1):
 raw=pathlib.Path(a,f'{i:02}-{n:04}.bgra').read_bytes()
 assert len(raw)==1536*1081*4
 return Image.frombytes('RGBA',(1536,1081),raw,'raw','BGRA').convert('RGB')
with (R/'pixels.csv').open('w') as f:
 w=csv.writer(f); w.writerow(['id','pair','pixels','gt2','gt8','gt32','peak','meanAbs','max_x','max_y'])
 for i in range(1,29):
  ims={}
  def diff(pair,x,y):
   d=np.abs(x-y);m=d.max(2);y,x=np.unravel_index(m.argmax(),m.shape)
   w.writerow([f'{i:02}',pair,*((m>v).sum() for v in (0,2,8,32)),m.max(),round(d.mean(),5),x,y])
  for a in 'ERBMP':
   im=get(a);p=R/'images'/a;p.mkdir(exist_ok=True,parents=True)
   im.save(p/f'{i:02}.png',compress_level=1)
   ims[a]=np.asarray(im,dtype=np.int16)
   for j in (0,2,3):
    ref=np.asarray(get(a,j),dtype=np.int16)
    if not np.array_equal(ref,ims[a]):diff(a+str(j)+'v1',ref,ims[a])
  for a,b in ['ER','EB','RB','RM','BP','EM','MP']:diff(a+b,ims[a],ims[b])
  f.flush()
