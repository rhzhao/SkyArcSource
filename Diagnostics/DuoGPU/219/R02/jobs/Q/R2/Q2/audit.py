import csv,hashlib,os,io,itertools,collections
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops
B=Path(os.environ['B'])
raw=(B/'index.csv').read_bytes()
assert hashlib.sha256(raw).hexdigest().startswith('777534316f0c87a0')
groups=collections.defaultdict(dict)
for i,(label,f,h) in enumerate(list(csv.reader(io.StringIO(raw.decode())))[1:],1):
 s,t,l=label.split('/')
 assert l not in groups[s,t,f]
 groups[s,t,f][l]=(i,h)
def get(k,l):
 s,t,f=k
 data=(B/s/t/l/f).read_bytes()
 i,h=groups[k][l]
 assert hashlib.sha256(data).hexdigest()==h
 img=Image.open(io.BytesIO(data))
 assert img.size==(2853,2007) and img.mode=='RGBA'
 img.load()
 return img
def metrics(a,b,off=(0,0)):
 d=ImageChops.difference(a,b)
 *rgb,alpha=d.split()
 m=np.asarray(ImageChops.lighter(ImageChops.lighter(rgb[0],rgb[1]),rgb[2]))
 hist=np.bincount(m.ravel(),minlength=256)
 n=m.size-hist[0]
 peak=int(m.max())
 if n:
  y,x=map(int,np.unravel_index(m.argmax(),m.shape))
  loc=(x+off[0],y+off[1])
  bbox=tuple(v+off[i%2] for i,v in enumerate(d.getbbox(alpha_only=False)))
  v=a.getpixel((x,y)),b.getpixel((x,y))
 else:loc=bbox=v=''
 return [m.size,n,*[hist[p:].sum() for p in (2,4,8,16,32,64,128)],peak,loc,v,bbox,round(sum(i*n for i,n in enumerate(d.histogram()[:256]))/(3*m.size)+sum((i%256)*n for i,n in enumerate(d.histogram()[256:768]))/(3*m.size),8),m.size-alpha.histogram()[0]]
header=['pixels','diff','ge2','ge4','ge8','ge16','ge32','ge64','ge128','max','peak_xy','peak_rgba','bbox_exclusive','mae_rgb','alpha_diff']
if __name__=='__main__':
 with open('verified.csv','w') as h, open('pairs.csv','w') as p:
  v=csv.writer(h);w=csv.writer(p)
  v.writerow(['index_ordinal','label','file','sha256_verified','pixel_sha256','alpha_range'])
  w.writerow(['scene','time','file','a','b']+header)
  for k,g in sorted(groups.items(),key=lambda x:({'Nora':0,'Survey':1,'Dome':2}[x[0][0]],x[0][1],x[0][2])):
   s,t,f=k
   imgs={l:get(k,l) for l in g}
   hashes={}
   for l,a in imgs.items():
    i,sha=g[l]
    hashes[l]=hashlib.sha256(a.tobytes()).hexdigest()
    v.writerow([i,'/'.join((s,t,l)),f,sha,hashes[l],a.getextrema()[-1]])
   cache={}
   for a,b in itertools.combinations(g,2):
    z=(hashes[a],hashes[b])
    if z not in cache:cache[z]=metrics(imgs[a],imgs[b])
    w.writerow([s,t,f,a,b]+cache[z])
   print(k,' '.join(''.join(i for i in g if hashes[i]==h) for h in dict.fromkeys(hashes.values())),max(q[1] for q in cache.values()),max(q[9] for q in cache.values()),flush=True)
   h.flush();p.flush()
