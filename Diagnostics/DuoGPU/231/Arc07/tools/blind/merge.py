from pathlib import Path
import hashlib,csv,sys,json
from collections import Counter,defaultdict
import numpy as np
from PIL import Image
if not __debug__:raise RuntimeError('verification disabled')
D=Path(__file__).resolve().parents[2]
L=D/'maclab'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def write(p,a):
 with p.open('x')as f:
  w=csv.DictWriter(f,list(a[0]));w.writeheader();w.writerows(a)
def merge(out):
 index=L/'blind/index.csv';order=L/'private/order.csv'
 records=[index,order,D/'jobs/G1/review.csv',D/'jobs/G2/review.csv',D/'jobs/G3/pairs.csv']
 h=[sha(x.read_bytes())for x in records]
 assert h[0]=='f1762b404f46173b26935e86a15b3db08a38ad4878d15dbce799c9f1ae97067d' and h[1]=='7aa5c92052496c28c87b89da28e8c3d2005043307c51fa6e13c2cd13149bd985'
 data=[read(p)for p in records]
 assert all([row['id']for row in t]==['%03d'%i for i in range(1,271)]for t in data)
 res=[];signals=[];group=defaultdict(Counter);seen=set()
 for line,pair,g1,g2,g3 in zip(*data):
  i=line['id'];s=pair['s'];m=pair['m']
  assert all((q['group'],q['seq'])==(line['group'],line['seq'])for q in [pair,g1,g2,g3])
  w=int(line['width']);y=int(line['height'])
  images=[]
  for side in ['L','R']:
   p=L/'blind'/line[side];src=Path(pair[side])
   assert p.name==i+'-'+side+pair['ext'] and not p.is_symlink() and p.is_file() and src.is_file()
   assert all((q[side],q['width'],q['height'])==(p.name,str(w),str(y))for q in [g1,g2,g3])
   blob=p.read_bytes()
   assert sha(blob)==line[side+'_sha']==g1[side+'_sha']
   if p.suffix=='.png':
    with Image.open(p)as im:
     assert im.size==(w,y)
     raw=im.convert('RGBA').tobytes()
     if src.suffix=='.png':assert src.read_bytes()==blob
     else:assert im.convert('RGBA').tobytes('raw','BGRA')==src.read_bytes()
    img=np.frombuffer(raw,'u1').reshape(y,w,4)
   else:
    assert blob==src.read_bytes()
    img=np.frombuffer(blob,'u1').reshape(y,w,4)[:,:,[2,1,0,3]]
    raw=img.tobytes()
   assert sha(raw)==g1[side+'_RGBA_sha']==g2[side+'_RGBA_sha256']
   images.append(raw)
  n=peak=0
  if images[0]!=images[1]:
   a,b=[np.frombuffer(k,'u1').reshape(y,w,4)for k in images]
   diff=b.astype('i2')-a;assert not diff[:,:,3].any()
   if pair['flip']=='True':diff=-diff
   yy,xx=np.nonzero(diff.any(2));n=len(xx);peak=int(np.abs(diff).max())
   for u,v in zip(xx,yy):
    signals.append(dict(id=i,serial=s,x=u,y=v,**dict(zip(['dR','dG','dB','dA'],diff[v,u]))))
  assert n==int(g1['diff_pixels'])==int(g2['diff_pixels'])==int(g3['diff_px'])
  assert peak==int(g1['max_abs'])==int(g2['max_abs'])==int(g3['max_abs'])
  assert all(t['alpha_changed'] in ('no','否') for t in (g1,g2,g3))
  key=tuple(sorted((sha(images[0]),sha(images[1]))));dup=key in seen;seen.add(key)
  label=dict(T='TILE',H='HLP5',n='P1A',w='P1B',z='229-FT',f='F-repeat',h='HLP-motion',b='F-motion')[m]
  group[label].update(dict(pairs=1,different=int(n>0),pixels=n,repeat_pixels=int(dup)*n))
  res.append(dict(id=i,source=label,serial=s,group=pair['group'],seq=pair['seq'],challenge='L' if pair['flip']=='True' else 'R',pixels=n,peak=peak,repeat_content=int(dup),votes=3))
 out.mkdir()
 write(out/'signed.csv',signals);write(out/'paired.csv',res)
 write(out/'by_kind.csv',[dict(test=k,**c)for k,c in group.items()])
 (out/'pinned.sha256').write_text(''.join(f'{t}  {p.relative_to(D)}\n' for p,t in zip(records,h)))
 print(len(seen),sum(x['pixels']for x in res),len([k for k in res if k['pixels']]))
 print((out/'by_kind.csv').read_text())
if __name__=='__main__':merge(D/'analysis'/sys.argv[1])
