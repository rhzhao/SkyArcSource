from pathlib import Path
import csv, hashlib, io
from PIL import Image
import numpy as np
base=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/04')
assert hashlib.sha256((base/'index.csv').read_bytes()).hexdigest()=='e687306ead2fe70b3b326859446dc053b2f9001ca1eb599e17807f203ed07b1a'
groups={}
for row in csv.DictReader((base/'index.csv').open()):
 scene,day,letter=row['label'].split('/')
 n=int(row['file'][6:10])
 key=scene+'-'+day
 groups.setdefault(key,{}).setdefault(n,{})[letter]=(base/row['label']/row['file'],row['sha256'])
assert len(groups)==10 and all(len(g)==30 for g in groups.values())
def read(key,n,l):
 p,h=groups[key][n][l]; b=p.read_bytes()
 assert hashlib.sha256(b).hexdigest()==h
 im=Image.open(io.BytesIO(b))
 assert im.size==(2853,2007)
 return im.convert('RGB')
def scan(task):
 k,n=task
 a,b=[read(k,n,l) for l in 'KL']
 x,y=[np.asarray(z.convert('L')) for z in [a,b]]
 diff=x.astype(np.int16)-y
 thumb=np.stack([np.asarray(z.resize((713,502),Image.Resampling.BOX)) for z in [a,b]])
 small=thumb[0].astype('i2')-thumb[1]
 tile=diff[:2000,:2850].reshape(40,50,57,50).mean((1,3))
 idx=np.unravel_index(abs(tile).argmax(),tile.shape)
 np.savez(f'{k}-frame-{n:04}.npz',thumb=thumb,tile=tile)
 return [k,n,x.mean(),y.mean(),abs(diff).mean(),(abs(diff)>35).mean(),abs(small).mean(),idx[1]*50,idx[0]*50,tile[idx],*[int((z>225).sum()) for z in [x,y]]]
if __name__=='__main__':
 import concurrent.futures
 with concurrent.futures.ThreadPoolExecutor(3) as pool, open('stats.csv','w') as f:
  w=csv.writer(f)
  w.writerow(['clip','n','K','L','mae','gt35','down','x','y','tile','Khi','Lhi'])
  for r in pool.map(scan,[(k,n) for i in [0,14,29,*range(1,14),*range(15,29)] for k in groups for n in [list(groups[k])[i]]]):
   w.writerow(r); f.flush()
