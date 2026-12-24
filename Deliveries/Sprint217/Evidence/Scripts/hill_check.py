"""Counterfactual terrain isolation using the 232 common frames of replay3."""
import csv, json
from PIL import Image
import numpy as np
from run import D,ROOT,digest
assert D==ROOT/'stock'
def load(p):
 meta=json.loads((p/'run.json').read_text())
 assert (p/'ok').exists() and meta['aircraft']=='Arc07'
 with (p/'raw.csv').open() as h: rows=list(csv.DictReader(h))
 assert len(rows)==690
 return meta['exe'],meta['route'],[tuple(r[k] for k in 'id frame x y z cx cy cz speed gear quality lib period'.split()) for r in rows]
def work():
 root=D/'nora'
 names=['A-1-1-strip-later','A-1-1-strip-roof','HeightFoot-1-1-strip-roof','HeightBand-1-1-strip-roof','HeightNear-1-1-strip-roof','M03stable-1-1-strip-roof','B-1-1-strip-roof']
 ids=[load(root/n) for n in names]
 assert all(i==ids[0] for i in ids)
 rows=[]
 for f in sorted((root/names[0]).glob('frame-*.png')):
  idx=int(f.stem.split('-')[-1])
  ref=np.asarray(Image.open(f).convert('RGB')).astype('i2')
  h=digest(f)
  for n in names[1:]:
   p=root/n/f.name
   if digest(p)==h:peak=x=y=nz=g2=g8=0;im=ref
   else:
    im=np.asarray(Image.open(p).convert('RGB')).astype('i2')
    d=np.abs(ref-im).max(axis=2)
    peak=d.max();y,x=np.unravel_index(np.argmax(d),d.shape)
    nz,g2,g8=[np.count_nonzero(d>v) for v in (0,2,8)]
   rows.append(dict(arm=n.split('-')[0],frame=idx,n=nz,gt2=g2,gt8=g8,peak=peak,x=x,y=y,base_1200_150=' '.join(map(str,ref[150,1200])),arm_1200_150=' '.join(map(str,im[150,1200]))))
 assert len(rows)==232*6
 with (D/'hills.csv').open('x') as out:
  w=csv.DictWriter(out,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 for r in rows:
  if r['frame']==488 or r['gt8']:print(r['arm'],r['frame'],r['gt8'],r['peak'],r['x'],r['y'],r['arm_1200_150'])
if __name__=='__main__':work()
