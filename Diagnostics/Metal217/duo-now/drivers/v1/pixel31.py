if __name__=='__main__':
    from DUO218.priority import preflight
    preflight()
"""Compare recorded frames. Report exact coordinates for all non-zero differences.
A/B repeatability thresholds are descriptive only. Any changed image at a new skip
requires attribution before accepting the proposed path.
"""
from data31 import *
from PIL import Image
import numpy as np
import hashlib
def compare(a,b):
 ah,bh=digest(a),digest(b)
 with Image.open(a) as ia:
  w,h=ia.size
  v=dict(w=w,h=h,changed=0,gt2=0,gt8=0,gt32=0,peak=0,sad=0,alpha=0,x='',y='',bbox='',shaA=ah,shaB=bh)
  if ah==bh: return v
  x=np.asarray(ia.convert('RGBA'),dtype=np.int16)
 with Image.open(b) as ib:
  assert ib.size==(w,h)
  y=np.asarray(ib.convert('RGBA'),dtype=np.int16)
 diff=np.abs(x-y)
 z=diff[:,:,:3].max(2); n=int((z>0).sum())
 v.update(changed=n,gt2=int((z>2).sum()),gt8=int((z>8).sum()),gt32=int((z>32).sum()),peak=int(z.max()),sad=int(diff[:,:,:3].sum()),alpha=int((diff[:,:,3]>0).sum()))
 if n:
  j,i=np.unravel_index(int(z.argmax()),z.shape)
  js=np.where(z.any(axis=1))[0];ii=np.where(z.any(axis=0))[0]
  v.update(x=int(i),y=int(j),bbox=';'.join(map(str,[ii.min(),js.min(),ii.max(),js.max()])),rgbA=';'.join(map(str,x[j,i,:3])),rgbB=';'.join(map(str,y[j,i,:3])))
 return v
def walks(a,b,required=0):
 for f in (a,b):assert f.is_dir(),f
 files={p.name for p in a.glob('*.png')};other={p.name for p in b.glob('*.png')}
 assert files==other and len(files)>0 and (not required or len(files)==required),(a,b,len(files),len(other),files^other)
 for f in sorted(files):
  yield dict(a=str(a.relative_to(D)),b=str(b.relative_to(D)),file=f,**compare(a/f,b/f))
def surveys(tag,x,y):
 a,b=[D/'survey'/n for n in (x,y)]
 assert all((d/'ok').exists() for d in [a,b])
 rows=[]
 for i,j in [('A','A'),('B','B'),('A','B'),('B','A')]:
  # Cross-process self-noise cannot be deduced from one intra-process pair.
  for r in walks(a/i,b/j,56):rows.append(dict(pair=i+j,**r))
 save(tag+'.csv',rows)
 print(tag,len(rows),sum(r['changed'] for r in rows),sum(r['gt8'] for r in rows),max(r['peak'] for r in rows))
def internal(tag,runs):
 rows=[]
 for n in runs:
  a=D/'survey'/n
  assert (a/'ok').is_file()
  vals=read(a/'diff.csv')
  for x in vals:rows.append(dict(run=n,**x))
  print(n,[(k,sum(int(v['n']) for v in vals if v['pair']==k),sum(int(v['gt8']) for v in vals if v['pair']==k),max(int(v['peak']) for v in vals if v['pair']==k)) for k in ('AA','BB','AB','AB2')])
 save(tag+'.csv',rows)
def nora(tag,x,y):
 a,b=[D/'nora'/n for n in (x,y)]
 assert all((d/'ok').exists() for d in [a,b])
 r=[raw(p) for p in [a,b]]
 rows=list(walks(a,b))
 for row in rows:
  name=Path(row['file']).stem
  if not name.startswith('frame-'):continue
  i=int(name.split('-')[1])
  assert all(r[0][i][k]==r[1][i][k] for k in POSE)
  row['same_cache']=int(('membership' in r[0][i]) and r[0][i]['membership']==r[1][i].get('membership'))
  row['mirror']=r[0][i]['planar']+r[1][i]['planar']
 save(tag+'.csv',rows)
 print(tag,len(rows),sum(v['changed'] for v in rows),sum(v['gt8'] for v in rows),max(v['peak'] for v in rows))
if __name__=='__main__':
 cmd=sys.argv[1]
 if cmd=='internal':internal(sys.argv[2],sys.argv[3:])
 elif cmd=='nora':nora(*sys.argv[2:])
 else:surveys(*sys.argv[1:])
