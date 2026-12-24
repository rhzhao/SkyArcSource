from cbd import classes,winner,flags
from run import D,ROOT,digest
from pathlib import Path
from PIL import Image
import numpy as np, csv, json,sys
assert D==ROOT/'stock'
def read(path):
 return np.asarray(Image.open(path).convert('RGB'))
def validate(paths):
 sig=[]
 for p in paths:
  assert (p/'ok').exists(),p
  r=json.loads((p/'run.json').read_text())
  parent=p.name.split('-')[0]
  base=D/'proof'/('M03stable' if parent=='B' else parent)
  assert r['aircraft']=='Arc07' and all(digest(base/name)==sha for name,sha in r['libs'].items())
  data=list(csv.DictReader((p/'raw.csv').open()))
  assert len(data)==690
  keys='frame id t x y z cx cy cz speed period quality lib proof skip planar'.split()
  sig.append((r['exe'],r['route'],[tuple(row[k] for k in keys) for row in data]))
 assert all(i==sig[0] for i in sig)
def unpack(a,b):
 # Integer range ±2 accommodates hardware conversion to BGRA8 sRGB.
 d=a.astype('i2')
 code=(d-22+7)//14
 valid=np.all((np.abs(d+b-255)<=3)&(np.abs(d-(code*14+22))<=2),axis=2)
 ix,k,f=np.moveaxis(code,2,0)
 valid &= (ix>0)&(ix<len(classes))&((k<=4)|((k>=7)&(k<=9)))&(k>=0)&(f>=0)&(f<=15)
 assert not np.any(valid&(k==0)&(f!=0))
 return np.where(valid,ix,0),k,f
def save(f,rows):
 with (D/f).open('x',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main(delta):
 masks=[D/'nora'/f'{m}-1-1-strip-mask' for m in ['MixCBD2','MixCBD2R']]
 runs=[D/'nora'/f'{m}-1-1-strip-delta{j}' for j,m in enumerate(('B','MixCutG','MixCutL','B'))] if delta else []
 validate(masks+runs)
 names=sorted(p.name for p in masks[0].glob('frame-*.png'))
 assert len(names)==81,len(names)
 rows=[]
 for n in names:
  i=int(n[6:10]);a,b=[read(p/n) for p in masks]
  assert a.shape==b.shape==(1081,1536,3)
  ix,k,f=unpack(a,b)
  x,y,z=np.broadcast_arrays(ix,k,f)
  if delta:
   r=[read(p/n).astype('i2') for p in runs]
   diff=[np.abs(im-r[0]).max(axis=2) for im in r[1:]]
  for m,c in enumerate(classes):
   who=ix==m
   row=dict(frame=i,t=round(i/30,5),group=c,pixels=int(who.sum()))
   if m==0:
    row.update(unclassified=int((who & np.any(a!=b,axis=2)).sum()))
   else:row.update(unclassified=0)
   if m==0:who=np.zeros_like(who)
   kv,fv=k[who],f[who]
   for j,label in enumerate(winner):row[label]=int(((kv%5)==j).sum())
   row.update(queries=int((kv!=0).sum()),weighted=int((kv>=5).sum()))
   for j,label in enumerate(flags):row[label]=int(((fv&(1<<j))!=0).sum())
   if delta:
    for name,d in zip(('glass','lake','repeat'),diff):
     row[name+'_nz']=int(((d>0)&(ix==m)).sum())
     row[name+'_gt2']=int(((d>2)&(ix==m)).sum())
     row[name+'_gt8']=int(((d>8)&(ix==m)).sum())
     row[name+'_stable']=int(((d>2)&(ix==m)&(diff[-1]==0)).sum())
   if m:assert sum(row[label] for label in winner)==row['pixels']
   rows.append(row)
  if i in (150,264,429,504,549,600):print(i,'visible',int((ix>0).sum()),'unclassified',rows[-len(classes)]['unclassified'],flush=True)
 assert sum(r['city'] for r in rows)>10000
 save('cbd-delta.csv' if delta else 'cbd-mask.csv',rows)
if __name__=='__main__':main('delta' in sys.argv)
