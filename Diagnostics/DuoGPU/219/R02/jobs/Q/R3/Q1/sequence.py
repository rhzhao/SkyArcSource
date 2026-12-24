from read import *
import numpy as np
with open('transitions.csv','w') as out:
 w=csv.writer(out); w.writerow(['view','period','to','gray_MAD','max_block_MAD','x','y','p99_block_MAD','max_abs_signed_mean','xs','ys'])
 for v,start in [('Port',186),('Lake',429),('East',489),('Roof',534)]:
  for t in ['Day','Dusk']:
   sheet=Image.new('RGB',(1500,6*228))
   draw=ImageDraw.Draw(sheet)
   for j in range(30):
    n=start+j; a='KL'[j%2]; im=get(v,n,t,a); x=j%5*300; y=j//5*228
    sheet.paste(im.resize((300,211),Image.Resampling.LANCZOS),(x,y+17)); draw.text((x+4,y+1),f'{v}/{t}/{a} {n:04}',fill='white')
    gray=np.asarray(im.convert('L'),dtype=np.int16)
    if j:
     d=gray-prev
     def blocks(z):
      return z[:1984,:2816].reshape(31,64,44,64).mean(axis=(1,3))
     m=blocks(abs(d)); s=abs(blocks(d)); iy,ix=np.unravel_index(m.argmax(),m.shape); jy,jx=np.unravel_index(s.argmax(),s.shape)
     w.writerow([v,t,f'{n:04}',round(abs(d).mean(),4),round(m.max(),3),ix*64,iy*64,round(np.percentile(m,99),3),round(s.max(),3),jx*64,jy*64])
    prev=gray
   sheet.save(f'tmp/{v}-{t}-{start:04}-{start+29:04}.png',compress_level=1)
   out.flush()
   print(v,t,flush=True)
