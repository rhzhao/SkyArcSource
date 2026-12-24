from verify import *
from PIL import Image
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
# 12x12 blocks at 1/4 res, search ±32px in x,y ±80; 1/2 sampled cost
def four(im):
 return np.array(im.crop((0,0,2832,1968)).convert('L').reduce(4),np.int16)
def blocks(a):
 return a.reshape(41,12,59,12).transpose(0,2,1,3).reshape(-1,12,12)
def test(p,c,n):
 iy,ix=np.indices((41,59)).reshape(2,-1)*12
 a,b=[sliding_window_view(np.pad(u,24,mode='edge'),(12,12)) for u in [p,n]]
 C=blocks(c)
 y=x=np.zeros_like(ix)
 for step,stride,ry,rx in [(4,4,5,2),(2,3,1,1),(1,2,1,1)]:
  best=np.full(len(ix),1e6); Y,X=y.copy(),x.copy()
  for dy in range(-ry,ry+1):
   for dx in range(-rx,rx+1):
    sy=np.clip(y+dy*step,-24,24); sx=np.clip(x+dx*step,-24,24)
    sl=slice(1,None,stride)
    v=C[:,sl,sl]
    P=a[iy+24-sy,ix+24-sx,sl,sl]; N=b[iy+24+sy,ix+24+sx,sl,sl]
    e=(np.abs(P-v)+np.abs(N-v)).mean((1,2))+.008*(abs(sy)+abs(sx))
    k=e<best; best[k]=e[k]; Y[k]=sy[k]; X[k]=sx[k]
  y,x=Y,X
 P=a[iy+24-y,ix+24-x]; N=b[iy+24+y,ix+24+x]
 change=C.mean((1,2))-(P+N).mean((1,2))/2
 gap=np.abs(P-N).mean((1,2))
 good=(iy>=24)&(iy<468)&(ix>=12)&(ix<696)
 score=(abs(change)-gap*.6)*good
 return np.column_stack((ix*4,iy*4,x*4,y*4,change,gap,score))[np.argsort(-score)[:10]]
with open('motion.csv','w') as o:
 print('scene,time,frame,x,y,dx,dy,middle_minus_neighbors,neighbor_gap,score',file=o)
 for (s,t),g in pairs.items():
  p=c=None
  for f,z in g.items():
   n=four(Image.open(z['K']))
   if p is not None:
    result=test(p,c,n)
    for v in result: print(s,t,f-1,*np.round(v,3),sep=',',file=o)
   p,c=c,n
  o.flush(); print(s,t,flush=True)
