from PIL import Image
import numpy as np
import sys
from pathlib import Path
I=Path(sys.argv[1])
def load(scene,sun,i):
 return np.asarray(Image.open(I/scene/sun/'K'/f'frame-{i:04d}.png').convert('RGB'),dtype=np.int16)
for sun in ('Day','Dusk'):
 for i in range(536,546):
  a=load('Roof',sun,i);r,g,b=a[1160:,1370:1430].transpose(2,0,1)
  c=r-np.maximum(g,b); idx=np.flatnonzero(c.max(axis=1)>45)
  print(sun,i,end=' ')
  for rows in np.split(idx,np.where(np.diff(idx)>1)[0]+1):
   if not len(rows): continue
   y=rows[c[rows].max(axis=1).argmax()];x=c[y].argmax()
   print((rows[0]+1160,rows[-1]+1160,x+1370,y+1160,a[y+1160,x+1370].tolist()),end=' ')
  print()
 for loc,i in [('Port',188),('Lake',444),('East',516),('Roof',547)]:
  a=load(loc,sun,i); y,x=np.where(a.min(axis=2)>=245);print(loc,i,'near-white',len(y),[(v,v+100,len(x[(x>=v)&(x<v+100)])) for v in np.unique(x//100)*100],y.min(),y.max())
 for i,x,y in [(489,1701,1560),(496,1751,1728),(500,1792,1856),(504,589,1938)]:
  a=load('East',sun,i); s=a[y-8:y+9,x-8:x+9];dy,dx=np.unravel_index(s.mean(axis=2).argmax(),s.shape[:2])
  print(sun,i,(x+dx-8,y+dy-8),s[dy,dx].tolist(),np.median(s,axis=(0,1)).tolist())
 for scene,i,boxes in [('East',489,[(1680,1585,1720,1605),(1810,1585,1850,1605),(1900,1325,1950,1375),(2080,1325,2130,1375)]),('Port',186,[(280,1680,320,1688),(280,1692,320,1700)]),('Lake',444,[(2140,500,2310,955),(2140,1180,2310,1410)]),('Roof',537,[(1220,1400,1570,1650)])]:
  a=load(scene,sun,i)
  for box in boxes:
   x,y,X,Y=box;print(scene,sun,i,box,round(a[y:Y,x:X].mean(),2))
