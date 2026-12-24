from read import *
import numpy as np
with open('lamp.csv','w') as f:
 w=csv.writer(f);w.writerow(['period','frame','seed_y','glow_x','glow_y','lamp_x','lamp_y','dy','glow_red','lamp_red','gap_red'])
 for t in ['Day','Dusk']:
  for n,y in enumerate([1249,1310,1381,1461,1551,1656,1784,1938],537):
   im=np.array(get('Roof',n,t).crop((1388,0,1413,2007)),dtype=int)
   z=im[:,:,0]-np.maximum(im[:,:,1],im[:,:,2])
   def peak(a,b):
    roi=z[a:b]; r,c=np.unravel_index(roi.argmax(),roi.shape)
    return int(c)+1388,int(r)+a, int(roi.max())
   x1,y1,h=peak(y-58,y-16)
   x2,y2,m=peak(y-10,y+10)
   r=[t,n,y,x1,y1,x2,y2,y2-y1,h,m,int(z[(y1+y2)//2].max())]
   w.writerow(r);print(r)
