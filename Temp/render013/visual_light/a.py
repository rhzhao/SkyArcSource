import numpy as np, os, pathlib
from PIL import Image
D=pathlib.Path(os.environ['TMPDIR'])
def read(t,v,f):return np.fromfile(t+v+'/'+v+'/'+f,np.uint8).reshape(1081,1536,4)[:,:,2::-1]
def diff(a,b):return abs(a.astype(np.int16)-b).max(-1)
if __name__=='__main__':
 for t in ('still','move'):
  for p in sorted(pathlib.Path(t+'A/A').glob('*bgra')):
   a,n,b,z=imgs=[read(t,v,p.name) for v in 'ANTZ']
   if t=='still' or p.name in ['35-3433.bgra','07-3333.bgra']:
    Image.fromarray(a).resize((512,360)).save(D/(p.stem+'-A.png'))
   s=[]
   for v,i,j in [('AN',a,n),('AT',a,b),('AZ',a,z),('NZ',z,n),('TZ',z,b)]:
    d=diff(i,j); y,x=map(int,np.unravel_index(d.argmax(),d.shape)); ys,xs=np.where(d>8)
    s.append(f'{v} {d.max()}@{x},{y} #{len(xs)}')
    if p.name=='35-3433.bgra' and len(xs):
     from collections import Counter
     print(v,Counter(zip((xs//80).tolist(),(ys//80).tolist())).most_common(12),i[y,x],j[y,x])
   print(t,p.name,*s)
