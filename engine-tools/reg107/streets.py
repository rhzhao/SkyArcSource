import numpy as np,zlib
a=zlib.decompress(open("graphics/assets/district-runtime.bin","rb").read())
n=np.frombuffer(a,'<u4',6)[4]
p=np.frombuffer(a,'<f4',n*7,24).reshape(-1,7)
x,y,z=p[(p[:,6]>=24)&(p[:,6]<=28)&(p[:,6]!=27),:3].T
g=np.fromfile('.local/reg107/original.f32','<f4').reshape(3073,3073)
q=np.fromfile('fixtures/world/foothills.bin','<u2')
tiles=np.vstack([np.full(1024,65535),q[9216:].reshape(-1,1024)])
h=g.copy()
k=tiles[q[:9216]].reshape(96,96,32,32).transpose(0,2,1,3).reshape(3072,3072)
h[:-1,:-1]=np.where(k==65535,h[:-1,:-1],k/8-512)
i,j=np.floor(x/16).astype(int)+1536,np.floor(z/16).astype(int)+1536
for r in (g,h):
 u,v=x/16%1,z/16%1
 b,c=r[j,i+1],r[j+1,i]
 height=np.where(u+v<1,r[j,i]*(1-u-v)+b*u+c*v,r[j+1,i+1]*(u+v-1)+b*(1-v)+c*(1-u))
 l=height>y+.02
 print(x.shape,l.sum())
 if l.any(): print(np.percentile([x[l],z[l],height[l]-y[l]],[0,50,100],axis=1))
