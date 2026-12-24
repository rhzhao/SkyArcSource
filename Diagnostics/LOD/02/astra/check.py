from PIL import Image
import numpy as np,sys
for s in [211,325,490,565]:
 def read(folder,arm='1'):
  return np.array(Image.open(f'{folder}/{s}-{arm}.png'),dtype=np.int16)[:,:,:3]
 prev='../../01/runs/final03'+('a' if s<400 else 'b')
 b=read('runs/base');t=read('runs/base','truth');y=read('runs/base','today');h=read(prev)
 assert np.array_equal(b,read(prev,'1s'))
 # Rays removed a dark detail while both controls agree with the original dark value.
 def light(x):return x.mean(2)
 l=light(b);mask=(light(h)-l>=25)&(abs(l-light(t))<=10)&(abs(l-light(y))<=10)
 false=(light(h)-l>=25)&(light(t)-l>=25)&(light(y)-l>=25)&(abs(light(h)-light(t))<=10)
 print("false proxy",s,false.sum())
 # 8-connected groups
 pts=set(zip(*np.where(mask)));groups=[]
 while pts:
  q=[pts.pop()]
  for j,i in q:
   for u in range(j-1,j+2):
    for v in range(i-1,i+2):
     if (u,v) in pts:q.append((u,v));pts.remove((u,v))
  groups.append(q)
 groups.sort(key=len,reverse=True)
 print(s,mask.sum(),len(groups),[(len(g),np.mean(g,axis=0).astype(int).tolist()) for g in groups[:4]])
 for d in ['base','gate']+sys.argv[1:]+(['isolate'] if s==211 else []):
  x=read('runs/'+d)
  if s==211:
   m=np.s_[750:800,465:545];print('crop',d,round(np.sqrt(((x[m].astype(float)-t[m])**2).mean()),3),int((x[m][:,:,0]+30<np.minimum(t[m][:,:,0],y[m][:,:,0])).sum()))
  print(d,'residual',int(((light(t)-light(x)>=25)&(light(y)-light(x)>=25)&false).sum()),'brighter25',int(((light(x)-l>=25)&mask).sum()),'abs to truth',round(abs(light(x)-light(t))[mask].mean(),2),'abs to today',round(abs(light(x)-light(y))[mask].mean(),2))
