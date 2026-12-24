from scan import *
def measure(k,n,cx,cy):
 d=[]
 for l in 'KL':
  a=np.asarray(read(k,n,l))[cy-66:cy+14,cx-15:cx+16].astype('f')
  r,g,b=a.transpose(2,0,1)
  strength=r-np.maximum(g,b)
  y,x=np.indices(strength.shape)
  X=x+cx-15;Y=y+cy-66
  ss=[]
  for isGlow in [True,False]:
   w=np.where(((Y<cy-13) if isGlow else (abs(Y-cy)<9)) & (abs(X-cx)<13),strength,0)
   w=np.maximum(w-max(20,0.52*w.max()),0)
   ss.extend([np.sum(X*w)/w.sum(),np.sum(Y*w)/w.sum()])
  d.append(ss+[ss[3]-ss[1],ss[0]-ss[2]])
 return np.round(d,1)
for name,coords in [('left',[(496,1323),(447,1385),(392,1452),(328,1527),(254,1608),(169,1702),(70,1807)]),('middle',[(1400,1247),(1401,1310),(1403,1380),(1403,1459),(1403,1549),(1402,1655),(1400,1782),(1397,1938)])]:
 for i,(x,y) in enumerate(coords):
  n=i+(534 if name=='left' else 537)
  for k in ['Roof-Day','Roof-Dusk']:
   print(name,k,n,measure(k,n,x,y).tolist())
