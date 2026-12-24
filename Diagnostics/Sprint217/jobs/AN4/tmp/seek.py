from geometry import *
for group,legs in [((5,0,81170),[6,13]),((4,380000,515000),[7]),((4,0,67000),[7])]:
 a,ids,c,n=load(*group)
 if group[1]==0 and group[0]==4:
  ext=load(3,0,68273)
  ext[1][:,0]+=2000000
  a,ids,c,n=[np.concatenate([x,y]) for x,y in zip((a,ids,c,n),ext)]
 trace=tracer(a)
 for leg in legs:
  eye,uv=setup(leg)
  p,d,s,ii=primary(leg,a,ids,n)
  if not len(ii):continue
  v=unit(p-eye); r=v-2*np.sum(v*n,axis=1)[:,None]*n
  q=p+np.where(r[:,1,None]<-.0001,np.clip((21-p[:,1,None])/np.minimum(-.0001,r[:,1,None]),0,600),600)*r
  end=uv(q)
  jj=ii[np.argsort(-np.max(abs(end[ii,:2]),axis=1))]
  jj=jj[np.max(abs(end[jj,:2]),axis=1)>.99][:350]
  found=[]
  for j in jj:
   pos,v,dist,o,r,b,hh=shoot(eye,uv,a,ids,n,trace,j)
   if not hh: continue
   for l,(t,h) in enumerate(hh):
    s1=uv(o+r*t)
    if max(abs(s1[:2]))<=1.: continue
    occ=trace(eye,v,.55,dist-.002)
    found.append((l,bool(occ),-float(max(abs(s1[:2]))),len(hh),ids[j].tolist(),ids[h].tolist(),t))
  print(group,leg,len(ii),len(jj),len(found),sorted(found)[:3])
