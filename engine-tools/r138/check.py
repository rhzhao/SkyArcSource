from read import *
from scipy.spatial import cKDTree
a,b=v[:904:2,:3:2].copy(),v[1:904:2,:3:2].copy()
a[1:],b[1:]=b[1:].copy(),a[1:].copy()
c=(a+b)/2
d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]
n=(a-b)/2
r=np.linalg.norm(n,axis=1)
n/=r[:,None]
k=cKDTree(c)
h=np.fromfile('.local/r138/base','<f4').reshape(3073,3073)
for i in [*range(0,30,5),*range(30,420,20),*range(420,452,4),451]:
 q=np.round((c[i]+n[i]*np.arange(-48,49,16)[:,None])/16).astype(int)+1536
 print(i,*c[i].round(1),d[i].round(),r[i].round(2),n[i].round(2),h[q[:,1],q[:,0]].round(2))
for batch,g in batches():
 dist,ii=k.query(g[:,9:12:2])
 ar=np.nonzero(dist<38)[0]
 if not len(ar):continue
 if batch==3:ar=ar[(ar<4938)|(ar>=5840)]
 print('batch',batch,len(ar))
 for m in ar[:25]:
  print(m,ii[m],dist[m].round(1),g[m,9:12].round(2),np.linalg.norm(g[m,:9].reshape(3,3),axis=1).round(2))
p=v[(v[:,6]>23)&(v[:,6]<=28)&(v[:,5]!=9.5)]
dist,ii=k.query(p[:,:3:2])
print('roads',Counter(ii[dist<35]//10))
