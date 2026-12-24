import numpy as np,zlib,struct,io
from collections import Counter
f=io.BytesIO(zlib.decompress(open('graphics/assets/district-runtime.bin','rb').read()))
key,nv,ni,nt,p,e=struct.unpack('<6I',f.read(24))
v=np.frombuffer(f.read(p*28),'<f4').reshape(-1,7)
idx=np.frombuffer(f.read(e*4),'<u4').reshape(-1,3)
def batches():
 for b in range(nt):
  n,t,c=struct.unpack('<3I',f.read(12))
  f.read(n*12+t*4)
  a=np.frombuffer(f.read(c*52),'<f4').reshape(-1,13)
  yield b,a
if __name__=='__main__':
 print(key,nv,ni,nt,p,e)
 for k in [10,27,0]:
  a=np.nonzero((v[:,6]==k)&((v[:,5]==9.5) if k==27 else True))[0]
  print(k,len(a),a[:5],a[-5:],v[a[:5]],v[a[-2:]])
 print(idx[:10])
 for b,a in batches():
  x,y,z=a[:,9:12].T
  ar=np.nonzero((x>1330)&(x<3900)&(z>-2890)&(z<-2210))[0]
  if not len(ar):continue
  print(b,len(a),len(ar),ar[:3],Counter(np.round(y[ar],2)).most_common(7))
  if b in [3,4,5,6,7,8]:
   for k in [22.61,23.95,23.46,22.98,23.51]:
    q=ar[abs(y[ar]-k)<.001]
    if len(q): print(k,len(q),q[:5],q[-5:],a[q[0]])
