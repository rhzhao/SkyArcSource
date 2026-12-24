import os,csv,json,itertools,math,hashlib,sys
from pathlib import Path
from PIL import Image
from collections import Counter
import numpy as np
d=Path(os.environ['D']);b=Path(os.environ['DEL']);t=b/'data'
def read(p):
   with p.open() as f:return list(csv.DictReader(f))
def save(name,rows):
   with (t/name).open('w',newline='') as f:
      w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
rows=[]
pose=read(d/'raw/192/native/run1/photos/data/flight.csv')
ids=[f'{n:02}' for n in range(1,57)]
fields='id t x y z yaw pitch bank speed mach scene'.split()
def slots(rows):return [[r[k] for k in fields] for r in rows]
for v,m in itertools.product([188,159,192],['native','balanced']):
   for q in ['run1','repeat','full']:
      if q=='full' and not (v==159 and m=='native'):continue
      p=d/'raw'/str(v)/m/q/'photos'
      if not (p/'valid.json').exists():continue
      meta=json.loads((p/'valid.json').read_text())
      motion=read(p/'data/flight.csv')
      assert slots(pose)==slots(motion),(v,m,q,[(idx,x,y) for idx,x,y in zip(ids,slots(pose),slots(motion)) if x!=y][:2])
      assert not sum(int(r['streaming']) for r in motion)
      hashes=set()
      for idx in ids:
        path=p/'data'/(idx+'.png')
        digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest not in hashes;hashes.add(digest)
        with Image.open(path) as im:
         assert im.format=='PNG' and list(im.size)==meta['resolution'][2:]
         a=np.asarray(im)[::8,::8,:3]
         luma=a[:,:,0]*.2126+a[:,:,1]*.7152+a[:,:,2]*.0722
         assert luma.max()-luma.min()>8
         rows.append(dict(id=idx,build=v,mode=m,label=q,width=im.width,height=im.height,avg_luma=round(float(luma.mean()),3),contrast=round(float(luma.std()),4),min_luma=round(float(luma.min()),3),max_luma=round(float(luma.max()),3),sha256=digest))
      print('OK',v,m,q,len(hashes),flush=True)
if '--final' in sys.argv:assert len(rows)==13*56
save('photo-qc.csv',sorted(rows,key=lambda r:(r['id'],r['label']!='run1',r['label']=='full',r['mode']=='balanced',[188,159,192].index(r['build']))))
