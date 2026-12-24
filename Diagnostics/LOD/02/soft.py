"""Visible change after the eye's own blur. soft.py dir serial arms [out.png]"""
import sys
from PIL import Image, ImageFilter; import numpy as np
d,s,arms=sys.argv[1:4]
def blur(k,r): return np.asarray(Image.open(f'{d}/{s}-{k}.png').filter(ImageFilter.GaussianBlur(r))).astype(float)
for r in (0,1.5,4):
    t=blur('truth',r); print(s,'sigma',r,{a:round(float(np.sqrt(((blur(a,r)-t)**2).mean())),2) for a in arms.split(',')})
if len(sys.argv)>4:
    t=blur('truth',4); a=arms.split(',')[-1]
    e=np.abs(blur(a,4)-t).max(2)
    Image.fromarray(np.clip(e*8,0,255).astype('uint8')).save(sys.argv[4])
    b=e[:1072,:1536].reshape(67,16,96,16).max((1,3)); i=np.argsort(-b.ravel())[:14]
    print('worst blocks x,y,diff',[(int(k%96*16),int(k//96*16),round(float(b.ravel()[k]),1)) for k in i])
