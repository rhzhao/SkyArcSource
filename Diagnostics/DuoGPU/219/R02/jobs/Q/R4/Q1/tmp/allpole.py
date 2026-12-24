from scan import *
from numpy.polynomial import Polynomial
fs=np.array([489,496,503,504,505,506,507,508,509,510])
xs=Polynomial.fit(fs,[1449,1456,1471,1475,1478,1482,1485,1489,1494,1498],3)
ys=Polynomial.fit(fs,[1403,1527,1699,1729,1761,1796,1833,1873,1916,1962],4)
for t in ['Day','Dusk']:
 for f in range(489,511):
  x,y=round(float(xs(f))),round(float(ys(f)))
  out=[]
  for k in 'KL':
   m=np.asarray(get('East/'+t,f,k).crop((x-10,y-9,x+11,y+26))).astype(float).mean(2)
   v,u=np.unravel_index(m[:17,5:16].argmax(),(17,11));u+=5
   im=m[v+4:v+14,u-4:u+5]
   out.extend([x+u-10,y+v-9,round(float(m[v,u])),round(float(np.ptp(im,axis=1).mean()))])
  print(t,f,*out)
