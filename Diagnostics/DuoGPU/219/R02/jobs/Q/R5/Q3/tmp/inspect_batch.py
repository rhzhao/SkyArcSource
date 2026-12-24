from audit import *
import numpy as np
from PIL import ImageDraw
tiles=[]
hashes=collections.defaultdict(list)
for i,r in enumerate(rows):
 l,f,h=r.values()
 with Image.open(files[l,f]) as img:
  arr=np.asarray(img)
  assert arr.shape==(2007,2853,4)
  hashes[hashlib.sha256(arr).hexdigest()].append(l+'/'+f)
  assert arr[:,:,3].min()==255
  w=460 if i<32 else 304
  t=Image.new('RGB',(w,round(w*2007/2853)+19))
  t.paste(img.convert('RGB').resize((w,t.height-19),Image.Resampling.LANCZOS),(0,19))
  ImageDraw.Draw(t).text((4,1),l+'/'+f,fill='white',font_size=14)
  tiles.append(t)
 if i in [7,15,23,31] or (i>=32 and (i-31)%24==0):
  C,N=(2,8) if i<32 else (6,24)
  sheet=Image.new('RGB',(t.width*C,t.height*(N//C)))
  for j,s in enumerate(tiles): sheet.paste(s,(s.width*(j%C),s.height*(j//C)))
  sheet.save(str(i+1)+'.png')
  tiles=[]
print(len(hashes),len(set(r['sha256'] for r in rows)))
