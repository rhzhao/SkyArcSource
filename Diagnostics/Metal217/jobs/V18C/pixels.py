from inspect217 import *
from PIL import Image,ImageChops
def check(a,b):
 with Image.open(a) as x,Image.open(b) as y:
  assert x.mode==y.mode=='RGBA' and x.size==y.size==(2853,2007)
  d=ImageChops.difference(x,y)
  r,g,b,alpha=d.split()
  m=ImageChops.lighter(ImageChops.lighter(r,g),b)
  hist=m.histogram()
  n=sum(hist[1:]); peak=m.getextrema()[1]
  loc=m.point([255 if v==peak else 0 for v in range(256)]).getbbox()
  print(n,sum(hist[2:]),sum(hist[9:]),peak,m.getbbox(),loc,alpha.getextrema())
for g,c in [('S',2),('D',2),('m',1),('m',2),('m',3)]:
 ds=paths(g)
 for i in range(1,2 if c==3 else 5):
  f='%02d.png'%i
  print(g,c,f,end=' ')
  check(ds[1 if g!='m' else 0]/f,ds[c]/f)
