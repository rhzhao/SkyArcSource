from probe import *
c,t,p,v,a=load(1,sys.argv[1] if len(sys.argv)>1 else 'orig')
for l in [1]:
 for i in np.where((c[:,16]==l)&(np.linalg.norm(c.view('f')[:,:3]-p[88256],axis=1)<c.view('f')[:,3]+10))[0]:
  u,n=c[i,14:16]
  for k,b in enumerate(t[u:u+n]):
   if b[3]==4294967295 or False:continue
   x=p[b[:3]].astype(float)
   if np.linalg.norm(x.mean(0)-p[88256])>24:continue
   N=np.cross(x[1]-x[0],x[2]-x[0]);
   if np.linalg.norm(N)<0.2:continue
   N/=np.linalg.norm(N)
   if abs(N[1])>.5 or N[2]<.65:continue
   if not (504<screen(x)[:,0].mean()<513 and 765<screen(x)[:,1].mean()<780):continue
   print(i,l,u+k,b[:3],N.round(3),screen(x)[:,:2].round(1).flatten(),x.round(2).flatten())
