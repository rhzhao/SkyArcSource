import os,sys,hashlib,csv,io
from pathlib import Path
from PIL import Image
import numpy as np
I=Path(sys.argv[1])
idx=(I/'index.csv').read_bytes()
assert hashlib.sha256(idx).hexdigest()=='850ef04203fe3cfb13e02e0732170969b6610e416bf445ce70bfe272a0a5bd0c'
rows=list(csv.DictReader(io.StringIO(idx.decode())))
data={(r['label'],r['file']):r['sha256'] for r in rows}
assert len(rows)==len(data)==480
def read(label,file):
 b=(I/label/file).read_bytes()
 assert hashlib.sha256(b).hexdigest()==data[label,file]
 im=Image.open(io.BytesIO(b))
 assert im.mode=='RGBA' and im.size==(2853,2007)
 a=np.asarray(im)
 assert a[:,:,3].min()==255
 return a[:,:,:3].copy()
with open('tmp/pairs.csv','w') as out:
 w=csv.writer(out);w.writerow('scene file sameSHA changed ge4 ge8 ge16 ge32 ge64 max x y MAE Kwhite Lwhite Kstep Lstep Lprev Kprev'.split())
 for loc,start in [('Port',186),('Lake',429),('East',489),('Roof',534)]:
  for sun in ['Day','Dusk']:
   scene=f'{loc}/{sun}';pk=pl=None
   for i in range(start,start+30):
    f=f'frame-{i:04}.png'; k,l=[read(scene+'/'+arm,f) for arm in 'KL']
    d=np.abs(np.subtract(k,l,dtype=np.int16)); m=d.max(axis=2)
    y,x=np.unravel_index(m.argmax(),m.shape)
    sk,sl=(a[::8,::8].astype(np.int16) for a in (k,l))
    step=[] if pk is None else [round(np.mean(np.abs(a-b)),5) for a,b in [(sk,pk),(sl,pl),(sk,pl),(sl,pk)]]
    w.writerow([scene,f,int(data[scene+'/K',f]==data[scene+'/L',f]),np.count_nonzero(m),*[np.count_nonzero(m>=n) for n in (4,8,16,32,64)],m[y,x],x,y,round(d.mean(),8),*[np.count_nonzero(a.min(axis=2)>=245) for a in (k,l)],*step]);out.flush()
    pk,pl=sk,sl
   print(scene,flush=True)
