from pathlib import Path
import csv,os
import numpy as np
from PIL import Image
root=Path(os.environ['B'])/'Dome'
# Name, x, y at 251, initial dx dy, patch halfwidth
landmarks=[
 ('gate',744,1163,-6,3,25),('oculus',1344,1256,-2,5,29),
 ('front',1328,1445,-2,7,34),('portico',1488,1503,0,8,27),
 ('rightGable',2053,1250,5,6,26),]
def match(prev,a,p,v,r):
 x,y=np.rint(p).astype(int);u,w=np.rint(v).astype(int)
 if not r+30<x<2853-r-30 or not r+30<y<2007-r-30:return None
 R=5;template=prev[y-r:y+r:2,x-r:x+r:2].astype(np.float32)
 area=a[y+w-R-r:y+w+R+r,x+u-R-r:x+u+R+r]
 win=np.lib.stride_tricks.sliding_window_view(area,(2*r,2*r))[:,:,::2,::2]
 errors=((win-template)**2).mean(axis=(2,3))
 i,j=np.unravel_index(errors.argmin(),errors.shape)
 def fit(e,i):
  if i==0 or i==len(e)-1:return 0
  l,c,h=e[i-1:i+2]
  return (l-h)/(2*(h+l-2*c)+1e-6)
 delta=np.array([u+j-R+fit(errors[i],j),w+i-R+fit(errors[:,j],i)])
 return p+delta,delta,errors[i,j]**.5
with open('paths.csv','w') as f,open('frames.csv','w') as h:
 log=csv.writer(f);log.writerow('time frame landmark x y dx dy patch_rmse meanY5 maxRedExcess21 xRed yRed'.split())
 whole=csv.writer(h);whole.writerow('time frame meanY meanAbsYchange percentAbsYover32 red_pixels_skyline oculus_x oculus_y red5_mean_excess wing_x wing_y cyan_count wx wy window_meanY41 window_deltaY41 window_deltaYmax window_delta_x window_delta_y'.split())
 caps={}
 for t,g in [('Day','K'),('Dusk','L')]:
  states={k:(np.array([x,y],float),np.array([u,v],float),r) for k,x,y,u,v,r in landmarks}
  for n in range(251,281):
   im=Image.open(root/t/g/f'frame-{n:04}.png')
   color=np.asarray(im)
   a=np.asarray(im.convert("L"))
   red=color[:,:,0].astype(np.int16)-np.maximum(color[:,:,1],color[:,:,2])
   for k,(p,v,r) in list(states.items()):
    if n>251:
     q=match(prev,a,p,v,r)
     if q is None:del states[k];continue
     p,v,e=q;states[k]=(p,v,r)
    else:e=0
    x,y=np.rint(p).astype(int)
    sub=red[y-10:y+11,x-10:x+11];iy,ix=np.unravel_index(sub.argmax(),sub.shape)
    log.writerow([t,n,k,*np.round(p,2),*(np.round(v,2) if n>251 else ['','']),round(e,2),round(a[y-2:y+3,x-2:x+3].mean(),2),sub.max(),ix+x-10,iy+y-10])
   delta=np.abs(a.astype(np.int16)-prev) if n>251 else None
   if t=="Day":caps[n]=states['oculus'][0].copy()
   x,y=np.rint(caps[n]+np.array([-5,(n-251)*0.25])).astype(int)
   r5=red[y-2:y+3,x-2:x+3].mean()
   chip=color[1390:1440,2060:2110,:3].astype(np.int16)
   cy,cx=np.where(np.minimum(chip[:,:,1],chip[:,:,2])-chip[:,:,0]>100)
   wx,wy=np.rint(states['rightGable'][0]).astype(int)
   tile=a[wy-20:wy+21,wx-20:wx+21].astype(np.int16)
   if n>251:
    diff=np.abs(tile-oldtile)
    yy,xx=np.unravel_index(diff.argmax(),diff.shape)
    dat=[round(diff.mean(),2),diff.max(),wx+xx-20,wy+yy-20]
   else:dat=['']*4
   oldtile=tile
   whole.writerow([t,n,round(a.mean(),4),round(delta.mean(),4) if n>251 else '',round((delta>32).mean()*100,3) if n>251 else '',(red[375:547,890:1900]>90).sum(),x,y,round(r5,2),round(cx.mean()+2060,1),round(cy.mean()+1390,1),len(cx),wx,wy,round(tile.mean(),2),*dat])
   prev=a
