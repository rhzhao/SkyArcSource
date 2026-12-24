from read import *
a,b=v[:904:2,:3:2].copy(),v[1:904:2,:3:2].copy()
a[1:],b[1:]=b[1:].copy(),a[1:].copy()
c=(a+b)/2
d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]
n=(a-b)/2
r=np.linalg.norm(n,axis=1)
n/=r[:,None]
h=np.fromfile('.local/r138/base','<f4').reshape(3073,3073)
for i in [*range(0,30,5),*range(30,420,20),*range(420,452,4),451]:
 q=np.round((c[i]+n[i]*np.arange(-48,49,16)[:,None])/16).astype(int)+1536
 print(i,*c[i].round(1),d[i].round(),r[i].round(2),n[i].round(2),h[q[:,1],q[:,0]].round(2))
