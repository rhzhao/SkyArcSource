from verify import *
from PIL import Image,ImageDraw
import numpy as np
with open('steps.csv','w') as o:
 print('scene,time,frame,mean_R,mean_G,mean_B,mae_RGB,pixels_max_channel_delta_ge_32,pixels_max_channel_delta_ge_96',file=o)
 for (s,t),g in pairs.items():
  grid=Image.new('RGB',(1800,6*272)); draw=ImageDraw.Draw(grid)
  prev=None
  for j,(f,z) in enumerate(g.items()):
   assert z['K'].read_bytes()==z['L'].read_bytes()
   im=Image.open(z['K'])
   assert im.getextrema()[3]==(255,255)
   im=im.convert('RGB')
   rgb=np.array(im)
   xx=j%5*360; yy=j//5*272
   draw.text((xx,yy),f'{s} {t} K=L {f:04d}',fill='white')
   grid.paste(im.resize((359,253)),(xx,yy+17))
   if j in [0,14,29]: im.resize((950,669)).save(f'tmp/{s}{t}-{f:04d}.png')
   d=['','','']
   if prev is not None:
    diff=np.abs(rgb.astype(np.int16)-prev)
    delta=diff.max(2)
    d=[round(diff.mean(),5),int((delta>=32).sum()),int((delta>=96).sum())]
   print(s,t,f,*[round(c.mean(),5) for c in rgb.transpose(2,0,1)],*d,sep=',',file=o,flush=True)
   prev=rgb
  grid.save(f'tmp/{s}{t}-{min(g):04d}-{max(g):04d}.png')
  print(s,t,flush=True)
