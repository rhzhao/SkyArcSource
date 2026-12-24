import numpy as np
import struct
def read(name):
 b = open('graphics/assets/'+name+'.mesh','rb').read()
 assert b[:8]==b'ARC09M01'
 c=12
 for i in range(struct.unpack_from('<I',b,8)[0]):
  part,nv,ni=struct.unpack_from('<3I',b,c); c+=12
  v=np.frombuffer(b,dtype='<f4',offset=c,count=11*nv).reshape(nv,11); c+=44*nv
  t=np.frombuffer(b,dtype='<u4',offset=c,count=ni).reshape(-1,3); c+=4*ni
  yield part,v,t
 assert c==len(b)
def mesh(name):
 alltri=[]; tags=[]
 for i,v,t in read(name):
  if i>2 and name!='outfit':continue
  alltri.append(v[:,:3][t]); tags.append(v[t[:,0],10])
 t=np.vstack(alltri)
 return t,t.mean(axis=1),np.hstack(tags),np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)/2
np.set_printoptions(precision=3,suppress=True)
if __name__=='__main__':
 for name in ['arc09','arc09-lod1','arc09-lod2','outfit']:
  print(name)
  for i,v,t in read(name):
   if i>2 and name!='outfit':continue
   for tag in np.unique(v[:,10]):
    p=v[v[:,10]==tag,:3]
    print('group',i,'rig',int(tag),'n',len(p),'bounds',p.min(axis=0),p.max(axis=0))
