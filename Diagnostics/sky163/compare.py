from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np,sys
p=Path('/tmp/sky163')
cases=sorted((p/'dev').glob('*/*.png'),key=lambda x:x.name)
dirs=sys.argv[1:]
def sheet(ids,out,w=316):
 h=int(w/1.6)
 canvas=Image.new("RGB",(w*(1+len(dirs)),(h+15)*len(ids)))
 for i,n in enumerate(ids):
  a=cases[n-1]
  for j,b in enumerate([a]+[p/d/a.name for d in dirs]):
   if not b.exists(): continue
   pic=Image.open(b).convert('RGB')
   canvas.paste(pic.resize((w,h)),(w*j,i*(h+15)+15))
   ImageDraw.Draw(canvas).text((w*j+6,i*(h+15)),b.stem+' '+b.parent.name)
 canvas.save(p/(out+'.jpg'),quality=92)
sheet([1,2,3,4],'out1');sheet([5,6,7,8],'out2');sheet([9,10,17,26],'out3')
