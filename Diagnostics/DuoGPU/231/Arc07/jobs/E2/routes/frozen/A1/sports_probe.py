"""Compare layer 03 only, no exported atlas or CLI build."""
from replay import *
import packets
print('generator',q.__name__,v.__name__)
m=v.trace_layer(3)
body=zlib.decompress(PACK[3].read_bytes())
off,sizes,detail,material,digest=packets.read_faces(body)
print('candidate',m.faces,m.vertices,m.indices, 'ref',struct.unpack_from('<8sIII',body))
for uid,r in logged.items():
 print('span',uid,r['face0'],r['face1'])
 rec=bytes(m.records)
 pos=0
 for j in range(m.faces):
  if j==r['face0']: start=pos
  pos+=6+rec[pos]*12+(12 if 24<=rec[pos+2]<=27 else 0)
  if j+1==r['face1']:
   print('bytes',start,pos,'fullspan match',body.find(rec[start:pos]),'back segment',body.find(rec[pos-300:pos]))
   break
for j,(x,y) in enumerate(zip(m.records,memoryview(body)[20:])):
 if x!=y:
  k=int(np.searchsorted(off,j+20,side='right')-1)
  print('delta',j,x,y,'first face',k,'within',j+20-off[k])
  for d,s in ((body,20),(m.records,0)):
   at=off[k]-20+s
   print('face',struct.unpack_from('<6B9f',d,at))
  break
