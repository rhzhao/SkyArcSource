# materials of the original triangles around a point
import struct,sys,collections,os
import numpy as np
f,x,y,z,r=sys.argv[1],*map(float,sys.argv[2:6])
b=open(f,'rb').read(); nv,ni,nt=struct.unpack_from('<3I',b,8)
v=np.frombuffer(b,'<f4',nv*11,20).reshape(nv,11); i=np.frombuffer(b,'<u4',ni,20+nv*44).reshape(-1,3)
c=(v[i[:,0],:3]+v[i[:,1],:3]+v[i[:,2],:3])/3
m=(abs(c-[x,y,z])<[r,2*r,r]).all(1); t=v[i[m,0]]
q=collections.Counter((float(a[10]),float(a[9]),tuple(np.round(a[6:9],3).tolist())) for a in t)
for k,n in q.most_common(16): print(n,k)
