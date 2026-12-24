import hashlib as h,csv,collections,io
from PIL import Image,ImageDraw
from pathlib import Path
import numpy as np
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/05')
rows=[(r['label']+'/'+r['file'], r['sha256']) for r in csv.DictReader(open(B/'index.csv'))]
assert len(rows)==len(set(k for k,s in rows))==224
if __name__=='__main__':
 c=collections.Counter()
 seen={}
 with open('checked.tsv','w') as f:
  for i,(k,s) in enumerate(rows):
   data=(B/k).read_bytes()
   assert h.sha256(data).hexdigest()==s,k
   im=Image.open(io.BytesIO(data))
   im.load()
   c[im.mode,im.size,im.getextrema()[-1]]+=1
   v=h.sha256(im.tobytes()).hexdigest()
   print(k,s,v,seen.setdefault(v,k),file=f,flush=True)
   if i%8==0 and i<32 or i>=32 and (i-32)%12==0:
    w,cols,count=(730,2,8) if i<32 else (505,3,12)
    height=round(w*2007/2853)
    out=Image.new('RGB',(w*cols,(height+21)*4))
    draw=ImageDraw.Draw(out)
    key=k.replace('/','-')
   x=(i%count if i<32 else (i-32)%count)
   a,b=x%cols*w,x//cols*(height+21)
   draw.text((a+6,b+2),k,fill='white',font_size=16)
   out.paste(im.resize((w,height),Image.Resampling.LANCZOS),(a,b+21))
   if x==count-1: 
    out.save(key)
    print(i+1,key,len(seen),flush=True)
 print(c)
