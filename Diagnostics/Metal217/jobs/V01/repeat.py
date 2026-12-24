from sample import *
from re import finditer
def delta(a,b):
 r,g,bl,al=ImageChops.difference(a,b).split()
 c=ImageChops.lighter(ImageChops.lighter(r,g),bl)
 w=a.width
 return {i:tuple(v-u for u,v in zip(a.getpixel((i%w,i//w)),b.getpixel((i%w,i//w)))) for m in finditer(b'[^\x00]',c.tobytes()) for i in [m.start()]}
for n in (5,25):
 a,b=[Image.open(path(n,2,t)) for t in ('hilloff','hillon')]
 aa,bb=[Image.open(path(n,2,t,'repeatAA')) if path(n,2,t,'repeatAA').exists() else x for t,x in [('hilloff',a),('hillon',b)]]
 m=delta(a,b);r=delta(aa,bb)
 noise=delta(a,aa).keys()|delta(b,bb).keys()
 stable={i:v for i,v in m.items() if i not in noise and r.get(i)==v}
 print(n,len(m),len(r),len(noise),len(stable),len(noise & r.keys()))
 assert stable==r and set(m)==set(r)|noise
for n in (10,24,38,52):
 a,b=[Image.open(path(n,1,'vis0',arm)) for arm in 'AB']
 print(n,compare(a,b))
