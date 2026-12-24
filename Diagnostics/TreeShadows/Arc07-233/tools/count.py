from pathlib import Path
import struct,zlib,numpy as np,sys
A=Path('graphics/assets')
out=[]
def count(filename,legacy=False):
 data=zlib.decompress((A/filename).read_bytes())
 offset=0
 def span(n,vec=False):
  nonlocal offset
  m=struct.unpack_from('<I',data,offset)[0]
  offset+=4
  a=offset;offset+=m*n
  return np.frombuffer(data,dtype='<f4',count=m*(n//4),offset=a).reshape(-1,n//4) if vec else m
 if legacy:
  for stride in [44,4,48,48,16]:span(stride)
  trees=span(44,True)[:,:9];span(16)
 else:
  n,nv,ni=struct.unpack_from('<III',data,8)
  offset=20
  for _ in range(n):offset+=6+data[offset]*12+12*(24<=data[offset+2]<=27)
  span(48);span(16);trees=span(36,True)
 assert offset==len(data),(filename,len(data),offset)
 mask=(A/'atlas154/port.bin').read_bytes()
 def drop(v):
  x,y,z=v[:3]
  return 560<=x<1360 and -3880<=z< -2680 and (mask[(int(z+3880)//2*400+int(x-560)//2)//8] & (1<<((int(z+3880)//2*400+int(x-560)//2)%8))!=0)
 kept=[v for v in trees if not drop(v)]
 print(filename,len(trees),len(kept))
 out.extend(kept)
count('atlas152/fused.z',True)
for k,l in enumerate([150,150,152,152,150,152,150,154],1):count(f'atlas{l}/{k:02}.z')
a=np.array(out)
print('total',len(a),'min',a.min(0),'max',a.max(0))
np.savetxt(Path(__file__).resolve().parents[1]/'checks'/ 'trees.csv',a,delimiter=',',header='x,y,z,h,r,tone,kind,angle,variant',comments='')
