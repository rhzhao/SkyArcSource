import os, hashlib, csv, itertools, io
from pathlib import Path
import numpy as np
from PIL import Image
b=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/01')
out=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
index=(b/'index.csv').read_bytes()
assert sha(index)=='c302d11b57616184b7642c7b99dd0afc3e331f07c96c239feed9bade9a2c65b2'
groups={}
for r in csv.DictReader(io.StringIO(index.decode())):
 l,f,h=r.values()
 g,a=l.rsplit('/',1)
 assert g.split('/')[0] in ('Survey','Nora','Dome','East') and Path(f).name==f
 group=groups.setdefault((g,f),{})
 assert a not in group
 group[a]=h
def get(g,f,a):
 data=(b/g/a/f).read_bytes()
 assert sha(data)==groups[g,f][a]
 im=Image.open(io.BytesIO(data))
 assert im.size==(2853,2007) and im.mode=='RGBA'
 return im
def run():
 with (out/'pairs.csv').open('w') as pf,(out/'spread.csv').open('w') as sf,(out/'checks.csv').open('w') as cf:
  p=csv.writer(pf);s=csv.writer(sf);c=csv.writer(cf)
  head='pixels maxDelta peakX peakY peakRGBA boxX0 boxY0 boxX1 boxY1 nGE2 nGE4 nGE8 nGE16 nGE32 nGE64'.split()
  p.writerow(['set','file','a','b']+head)
  s.writerow(['set','file','identicalPNG']+head+['alphaDiff','top32x32_x','top32x32_y','top32x32_count'])
  c.writerow(['set','file','letter','sha256_verified','alphaMin','alphaMax'])
  def stats(diff):
   if diff is None:return [0,0]+['']*7+[0]*6
   m=np.maximum.reduce([diff[:,:,i] for i in range(4)])
   y,x=np.nonzero(m)
   if not len(x):return stats(None)
   iy,ix=np.unravel_index(m.argmax(),m.shape)
   k=np.argmax(diff[iy,ix])
   return [len(x),m[iy,ix],ix,iy,'RGBA'[k],x.min(),y.min(),x.max(),y.max()]+[int((m>=t).sum()) for t in (2,4,8,16,32,64)]
  for (g,f),d in groups.items():
   ims={}
   for a,h in d.items():
    im=get(g,f,a)
    if h not in ims:ims[h]=np.asarray(im)
    c.writerow([g,f,a,h,*im.getextrema()[3]])
   if len(d)<2:continue
   cache={}
   for a,z in itertools.combinations(d,2):
    h,j=sorted((d[a],d[z]))
    if h!=j and (h,j) not in cache:
     cache[h,j]=stats(np.maximum(ims[h],ims[j])-np.minimum(ims[h],ims[j]))
    p.writerow([g,f,a,z]+cache.get((h,j),stats(None)))
   aliases='/'.join(''.join(a for a in d if d[a]==h) for h in ims)
   di=None; extra=[0,'','',0]
   if len(ims)>1:
    di=np.maximum.reduce(list(ims.values()))-np.minimum.reduce(list(ims.values()))
    m=np.any(di!=0,axis=2)
    counts=np.add.reduceat(np.add.reduceat(m,np.arange(0,m.shape[0],32),axis=0),np.arange(0,m.shape[1],32),axis=1)
    y,x=np.unravel_index(counts.argmax(),counts.shape)
    extra=[np.count_nonzero(di[:,:,3]),x*32,y*32,counts[y,x]]
   s.writerow([g,f,aliases]+stats(di)+extra)
   pf.flush();sf.flush();cf.flush()
if __name__=='__main__':run()
