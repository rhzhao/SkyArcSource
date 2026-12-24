from pathlib import Path
from PIL import Image
import numpy as np,csv,os
out=Path(os.environ['TMPDIR'])
rows=list(csv.DictReader(open('flight.csv')))
for i in sorted(set(r['id'] for r in rows)):
 paths=sorted(Path('.').glob(f'{i}-*.png'))
 frame=[r for r in rows if r['id']==i]
 print(i,[(f,set(r[f] for r in frame))for f in 'id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h pose'.split() if len(set(r[f] for r in frame))!=1])
 ref=Image.open(paths[-1]); ref.resize((960,675)).save(out/paths[-1].name)
 a=np.asarray(ref).astype('int16')
 for p in paths[:-1]:
  b=np.asarray(Image.open(p)); diff=np.abs(a-b); d=diff.max(2); y,x=np.where(d>0)
  print(p,len(y),diff.max(),round(diff.mean(),7),[x.min(),y.min(),x.max(),y.max()] if len(y) else '', np.unravel_index(d.argmax(),d.shape),np.sum(d>2),np.sum(d>8),flush=True)
  if d.max()>2:
   m=(d[:1984,:2816].reshape(31,64,44,64)>2).sum((1,3))
   print('tiles', [(int(j%44)*64,int(j//44)*64,int(m.flat[j])) for j in np.argsort(-m.flatten())[:5]],flush=True)
