from geometry import *
for group,legs in [((5,0,81170),[6,13]),((4,0,110000),[7]),((4,280000,416000),[7,13,6])]:
 a,ids,c,n=load(*group)
 trace=tracer(a)
 for leg in legs:
  eye,uv=setup(leg)
  p,d,s,ii=primary(leg,a,ids,n)
  if not len(ii):continue
  # First look at selected edge and then distributed receivers.
  ii=ii[np.argsort(-np.max(abs(s[ii,:2]),axis=1))]
  jj=np.unique(np.r_[ii[:100],ii[::max(1,len(ii)//320)]])
  found=[]
  for j in jj:
   pos,v,dist,o,r,b,hh=shoot(eye,uv,a,ids,n,trace,j)
   if not hh:continue
   t,h=hh[0]; s1=uv(o+r*t)
   if trace(eye,v,.55,dist-.002): continue
   ties=[k for u,k in hh if u==t]
   diff=len({(*c[w].tolist(),ids[w,2]) for w in ties})>1
   found.append((float(max(abs(s1[:2]))),len(hh),len(ties),diff,ids[j].tolist(),[ids[k].tolist() for k in ties[:3]],t))
  print(group,leg,len(found))
  for key in (lambda t:t[0],lambda t:t[1],lambda t:(t[3],t[2])):
   print(max(found,key=key,default=None))
