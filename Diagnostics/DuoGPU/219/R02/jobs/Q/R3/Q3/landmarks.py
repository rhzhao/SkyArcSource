from verify import *
import numpy as np
from PIL import Image
def runs(ok):
 i=np.where(ok)[0]
 return np.split(i,np.where(np.diff(i)>1)[0]+1) if len(i) else []
def red(a):
 r,g,b=a.transpose(2,0,1)
 return r-np.maximum(g,b)
def spot(a,x0,y0):
 redmap=red(a)
 result=[]
 for q in runs(redmap.max(1)>=35):
  if q.size<2:continue
  y,x=np.unravel_index(redmap[q].argmax(),redmap[q].shape)
  result.append((x+x0,q[y]+y0,redmap[q[y],x],q[0]+y0,q[-1]+y0))
 return [[int(v) for v in t] for t in result]
if __name__=='__main__':
 for t in ('Day','Dusk'):
  for f,z in pairs['Roof',t].items():
   if f>545:break
   im=np.array(Image.open(z['K']).convert('RGB').crop((1360,1190,1440,2007)),dtype=np.int16)
   print(t,f,spot(im,1360,1190))
 for t in ('Day','Dusk'):
  for f in (429,443,458):
   im=np.array(Image.open(pairs['Lake',t][f]['K']).convert('RGB'),np.int16)
   for y in [640,1320]:
    print(t,f,y,np.round(im[y:y+96,1800:2824,0].reshape(96,32,32).mean((0,2))).astype(int))
 for s,fs,box in [('Port',[186,200,215],(1000,400,2050,830)),('East',[489,496,503,507],(1500,1320,2500,2007))]:
  for f in fs:
   im=Image.open(pairs[s,'Dusk'][f]['K']).convert('RGB').crop(box)
   im.save(f'tmp/{s}Dusk-{f:04d}-ref.png')
