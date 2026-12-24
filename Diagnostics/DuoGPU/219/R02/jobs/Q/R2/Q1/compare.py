from pathlib import Path
import csv,os,itertools
from PIL import Image
import numpy as np
b=Path(os.environ['B'])
def read(s,d,l,n):
 return np.asarray(Image.open(b/s/d/l/n))
def stats(z):
 y,x=np.nonzero(z)
 if not len(x):return [0]+['']*10
 m=z[y,x]; i=m.argmax()
 return [len(x),x.min(),y.min(),x.max(),y.max(),x[i],y[i],m[i],sum(m>=2),sum(m>=8),sum(m>=32)]
def px(col):return '/'.join(map(str,col))
with open('pairs.csv','w') as fp,open('pixels.csv','w') as fx,open('tiles.csv','w') as ft:
 p=csv.writer(fp); q=csv.writer(fx); t=csv.writer(ft)
 key=['series','period','file','a','b']; fields=['changed','x0','y0','x1','y1','peakX','peakY','max','ge2','ge8','ge32']
 p.writerow(key+fields)
 q.writerow(key+['x','y','rgbaA','rgbaB','max'])
 t.writerow(key+['left','top']+fields)
 for s,d,n,eq in list(csv.reader(open('equivalence.csv')))[1:]:
  groups=eq.split()
  for a,c in itertools.combinations(groups,2):
   A=read(s,d,a[0],n);C=read(s,d,c[0],n)
   z=np.abs(A.astype('int16')-C).max(axis=2)
   k=[s,d,n,a,c]
   row=k+stats(z); p.writerow(row);print(*row,flush=True)
   y,x=np.nonzero(z)
   for x0,y0 in sorted(set(zip(x//128*128,y//128*128))):
    u=stats(z[y0:y0+128,x0:x0+128]);u[1:7]=[v+w for v,w in zip(u[1:7],[x0,y0]*3)];t.writerow(k+[x0,y0]+u)
   if len(x)<=100000:
    for i,j in zip(x,y):q.writerow(k+[i,j,px(A[j,i]),px(C[j,i]),z[j,i]])
