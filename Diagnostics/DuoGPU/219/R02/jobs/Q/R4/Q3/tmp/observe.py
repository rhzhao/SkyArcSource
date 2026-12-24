from PIL import Image,ImageDraw
from pathlib import Path
import os,csv,hashlib,numpy as np,itertools,io
b=Path(os.environ['B'])
rows=list(csv.DictReader(open(b/'index.csv')))
assert len(rows)==len(set((r['label'],r['file']) for r in rows))==600
paths={}
for r in rows:
 s,t,k=r['label'].split('/')
 n=int(r['file'][6:10])
 paths.setdefault(s+t[1]+k,{})[n]=b/r['label']/r['file']
def im(g,n):
 return Image.open(paths[g][n])
if __name__=='__main__':
 from concurrent.futures import ThreadPoolExecutor
 def get(r):
  d=(b/r['label']/r['file']).read_bytes()
  assert hashlib.sha256(d).hexdigest()==r['sha256']
  a=Image.open(io.BytesIO(d));assert a.size==(2853,2007)
  return a.convert('L'),a.resize((235,165),Image.Resampling.BOX)
 with ThreadPoolExecutor(3) as pool:
  for j,(g,p) in enumerate(paths.items()):
   assert list(p)==list(range(min(p),min(p)+30))
   page=Image.new('RGB',(235*6,185*5));draw=ImageDraw.Draw(page)
   prev=None; stats=[]
   for i,(a,c) in enumerate(pool.map(get,rows[j*30:(j+1)*30])):
    n=min(p)+i;x=i%6*235;y=i//6*185;page.paste(c,(x,y+20));draw.text((x,y),g+' '+str(n))
    a=np.array(a)
    if prev is not None:
     delta=np.maximum(a,prev)-np.minimum(a,prev)
     stats.append((n,round(delta.mean(),2),int((delta>65).sum())))
    prev=a
    if g[-1]=='K':np.save(str(n),a)
    else:
     k=np.load(str(n)+'.npy');delta=np.maximum(a,k)-np.minimum(a,k)
     print('pair',g,n,round(delta.mean(),3),(delta>32).sum(),(delta>80).sum(),file=open('pairs','a'))
   page.save(g+'.png');print(g,stats,flush=True)
