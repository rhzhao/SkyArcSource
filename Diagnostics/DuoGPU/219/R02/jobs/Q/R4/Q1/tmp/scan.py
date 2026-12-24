import os,csv,hashlib,io,itertools
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
B=Path(os.environ['B'])
rows=list(csv.DictReader(open(B/'index.csv')))
paths={(r['label'][:-2],int(r['file'][6:10]),r['label'][-1]):r for r in rows}
assert len(paths)==len(rows)==600
def get(s,f,k):
 r=paths[s,f,k]; b=(B/r['label']/r['file']).read_bytes()
 assert hashlib.sha256(b).hexdigest()==r['sha256']
 i=Image.open(io.BytesIO(b))
 assert i.size==(2853,2007)
 return i.convert('RGB')
groups={s:sorted(f for a,f,k in paths if a==s and k=='K') for s,_,_ in paths}
def idd(s):return s.replace('/','')
if __name__=='__main__':
 for s in sorted(groups,key=lambda a:['East','Port','Dome','Lake','Roof'].index(a.split('/')[0])):
  fs=groups[s]; assert fs==list(range(fs[0],fs[0]+30))
  out=[]; prev=None
  for f in fs:
   ims=[get(s,f,k) for k in 'KL']
   tiny=np.stack([np.asarray(i.resize((475,334),Image.Resampling.BOX)) for i in ims])
   out.append(tiny)
   if f in (fs[0],fs[14],fs[-1]):
    board=Image.new('RGB',(1902,669))
    for j,im in enumerate(ims):board.paste(im.resize((951,669)),(951*j,0))
    board.save(f'{idd(s)}-frame-{f:04}.jpg',quality=93)
   d=np.abs(tiny[0].astype('int16')-tiny[1]).mean(2)
   print(s,f,round(d.mean(),2),round(d.max(),2),np.sum(d>20),flush=True)
  np.save(idd(s),np.array(out))
