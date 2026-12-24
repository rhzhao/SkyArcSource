import io,hashlib,csv,struct
from pathlib import Path
from PIL import Image
I=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/03')
sha=lambda b:hashlib.sha256(b).hexdigest()
idx=I/'index.csv'
assert sha(idx.read_bytes())=='850ef04203fe3cfb13e02e0732170969b6610e416bf445ce70bfe272a0a5bd0c'
r=list(csv.DictReader(idx.open()))
lookup={(x['label'],x['file']):x['sha256'] for x in r}
assert len(lookup)==len(r)==480
with open('pairs.csv','w') as out:
 w=csv.writer(out); w.writerow(['view','period','file','sha256_K','sha256_L','byte_equal','bytes_each'])
 for view,start in [('Port',186),('Lake',429),('East',489),('Roof',534)]:
  for period in ['Day','Dusk']:
   for n in range(start,start+30):
    f=f'frame-{n:04}.png'; buf=[]; checks=[]
    for a in ['K','L']:
     g=f'{view}/{period}/{a}'
     p=I/g/f
     assert p.resolve().is_relative_to(I)
     b=p.read_bytes()
     h=sha(b)
     assert h==lookup[g,f]
     checks.append(h); buf.append(b)
    assert buf[0]==buf[1],(view,period,f)
    im=Image.open(io.BytesIO(buf[0]))
    assert im.mode=='RGBA' and im.size==(2853,2007) and getattr(im,'n_frames',1)==1
    im.verify()
    w.writerow([view,period,f,*checks,True,len(b)])
   print(view,period,'OK',flush=True)
print('distinct',len(set(lookup.values())))
