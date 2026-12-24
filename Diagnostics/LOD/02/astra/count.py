from probe import *
d=sys.argv[1]
r=np.loadtxt(('orig' if d in ('gate','dense','verified') else d)+'-risk.csv',delimiter=',',skiprows=1,ndmin=2)
print(d,len(r),len(set(map(tuple,r[:,:2]))))
for s in [211,325,490,565]:
 for mir in (0,1):
  cnt=0;clusters=0
  for i in range(23):
   z=r[r[:,0]==i];c=load(i,d)[0];o,e,m=view(s);e[1]*=1-2*mir;x=z[:,7:10].copy()
   vis=(np.linalg.norm(x-e,axis=1)<3250)&(((e-x)[:,[0,2]]*z[:,10:]).sum(1)>0)
   x[:,1]*=1-2*mir;w=screen(x,s);ids=z[:,1].astype(int)
   ok=vis&(w[:,2]>0)&(w[:,0]>0)&(w[:,0]<1536)&(w[:,1]>0)&(w[:,1]<1081)&cut(c,e,541 if mir else 1081)[ids]
   cnt+=ok.sum();clusters+=len(set(ids[ok]))
  print(s,mir,cnt,clusters)
