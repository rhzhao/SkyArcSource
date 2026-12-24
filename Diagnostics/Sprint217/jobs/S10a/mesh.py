from pathlib import Path
from struct import unpack_from as read
from collections import Counter
base=Path(__file__).resolve().parents[2]/"frozen/graphics/assets"
for name in ("arc49","arc49-lod1","arc49-lod2","arc49-outfit"):
 b=(base/(name+".mesh")).read_bytes()
 assert b[:8]==b"ARC09M01"
 o=12
 hits=Counter()
 mixed=Counter()
 for k in range(read("<I",b,8)[0]):
  group,n,m=read("<III",b,o)
  assert group==k and m%3==0
  o+=12
  tags=[read("<ff",b,o+44*i+36) for i in range(n)]
  o+=44*n
  for j in range(0,m,3):
   tri={tags[i] for i in read("<III",b,o+4*j)}
   if len(tri)>1: mixed[tuple(sorted(tri))]+=1
   hits[next(iter(tri)) if len(tri)==1 else (-1,-1)]+=1
  o+=4*m
 assert o==len(b)
 print(name, 'raw(w,part):triangles',sorted(hits.items()))
 print("mixed",mixed)
