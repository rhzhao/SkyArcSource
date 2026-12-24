from measure import *
from PIL import Image
import numpy as np
out=[]
for n in ('08','22'):
 for a in 'ERB':
  image=np.asarray(Image.open(R/f'images/{a}/{n}.png'))
  h,w=image.shape[:2]
  y=int(h*790.5/1081);x=int(w*530/1536+0.5)
  g=image[:,:,1]; yy=np.arange(h);xx=np.arange(w)
  # Strips spanning the same footprint on both sides in 1536 x 1081 space
  def strip(l,r):
   ix=(xx+.5)*1536/w
   iy=(yy+.5)*1081/h
   return round(float(np.mean(g[(iy>=788)&(iy<793),:][:,(ix>=l)&(ix<r)])),3)
  before=strip(527,529);after=strip(531,533)
  out.append(dict(id=n,arm=a,x=x,y=y,green_left=before,green_right=after,right_minus_left=round(after-before,3),row=' '.join(map(str,g[y,x-5:x+6]))))
save('water.csv',out)
