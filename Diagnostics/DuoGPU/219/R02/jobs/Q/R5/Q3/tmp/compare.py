from audit import *
import numpy as np
def read(t,a,k):
 return np.asarray(Image.open(files[f'Scene1/{t}/{a}',f'DYN-{k:02}.png']))[:,:,:3]
def diff(a,b):
 d=np.max(np.abs(b.astype(np.int16)-a),axis=2)
 y,x=np.nonzero(d)
 if not y.size:return '0'
 j,i=np.unravel_index(d.argmax(),d.shape)
 return f'{y.size} bbox {x.min()},{y.min()}-{x.max()},{y.max()} max {d.max()} @{i},{j} {a[j,i]} to {b[j,i]}'
def runs(xs,gap=10):
 return [(int(g[0]),int(g[-1]),len(g)) for g in np.split(xs,np.where(np.diff(xs)>gap)[0]+1) if len(g)]
if __name__=='__main__':
 for t,st in [('Day','KRLON'),('Dusk','MLQKR')]:
  for k in range(1,7):
   a,b,c,d,e=[read(t,ch,k) for ch in st]
   print(t,k,'color',diff(a,b))
   mask=np.any(a!=b,axis=2)
   for x1,x2,_ in runs(np.flatnonzero(mask.any(0))):
    m=mask[:,x1:x2+1]
    print(x1,x2,m.sum(),runs(np.flatnonzero(m.any(1))))
   print('off',diff(c,a),'shore',diff(c,d),'water',diff(c,e))
