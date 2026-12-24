"""Read-only selection of a real 29 facade and a pair of street points for Dev probes."""
import zlib, struct, csv, math
from pathlib import Path
data=zlib.decompress(Path('graphics/assets/atlas150/02.z').read_bytes())
owners=zlib.decompress(Path('crates/sky-world/src/battle/registry/owners.bin').read_bytes())
grade=Path('graphics/assets/atlas148/grade.f32').read_bytes()
ofs=8
for n in [1,2]:
 faces, runs, boxes, lamps, lights=struct.unpack_from('<5I',owners,ofs)
 ofs+=20
 ids=[]
 for i in range(runs):
  count, owner=struct.unpack_from('<2I',owners,ofs)
  ids.extend([owner]*count);ofs+=8
 block_ids=struct.unpack_from(f'<{boxes}I',owners,ofs);ofs+=4*(boxes+lamps+lights)
assert faces==struct.unpack_from('<I',data,8)[0] and len(ids)==faces
pos=20
walls=[]
for f,id in enumerate(ids):
 n,detail,material=data[pos:pos+3]
 if id==29:
  pts=[struct.unpack_from('<3f',data,pos+6+12*j) for j in range(n)]
  walls.append((f,detail,material,pts))
 pos+=6+12*n+(12 if 24<=material<=27 else 0)
assert boxes==struct.unpack_from('<I',data,pos)[0]
def ground(x,z):
 u,v=(x-64)/16,(z+5536)/16
 post=lambda i,j:struct.unpack_from('<f',grade,8*(292*(int(v)+j)+int(u)+i))[0]
 a,b,c,d=post(0,0),post(1,0),post(0,1),post(1,1)
 u,v=u%1,v%1
 return a+(b-a)*u+(c-a)*v if u+v<=1 else d+(c-d)*(1-u)+(b-d)*(1-v)
for k,id in enumerate(block_ids):
 if id!=29: continue
 box=struct.unpack_from('<12f',data,pos+4+48*k)
 print("shell",k,box)
 x,y,z,hx,hy,hz,ux,uz=box[:8]
 print("centre bed",ground(x,z))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def cross(v,w):return v[1]*w[2]-v[2]*w[1],v[2]*w[0]-v[0]*w[2],v[0]*w[1]-v[1]*w[0]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def hit(p,n,tri):
 a,b,c=tri
 e,f=sub(b,a),sub(c,a)
 h=cross(n,f); det=dot(e,h)
 if abs(det)<1e-6:return False
 q=sub(p,a);u=dot(q,h)/det
 if u<0 or u>1:return False
 r=cross(q,e); v=dot(n,r)/det
 if v<0 or v+u>1:return False
 t=dot(r,f)/det
 return .12<t<25.
found=[]
for k,det,m,q in walls:
 n=cross(sub(q[1],q[0]),sub(q[2],q[0]))
 area=math.hypot(*n)
 if area<1 or abs(n[1])>.01*area:continue
 p=tuple(sum(row[j] for row in q)/len(q) for j in range(3))
 if (p[0]-x)*n[0]+(p[2]-z)*n[2]<0:area=-area
 n=tuple(v/area for v in n)
 depth=min(hx-abs((p[0]-x)*ux+(p[2]-z)*uz),hy-abs(p[1]-y),hz-abs((p[2]-z)*ux-(p[0]-x)*uz))
 if not 1<depth<=2:continue
 if any(hit(p,n,s[:3]) or (len(s)==4 and hit(p,n,[s[i] for i in(0,2,3)])) for _,_,_,s in walls):continue
 found.append((abs(area),k,det,m,p,n,depth,q))
_,face,_,_,p,n,depth,_=next(s for s in found if s[1]==61576)
local=lambda a:(dot(a,(ux,0,uz)),a[1],dot(a,(-uz,0,ux)))
o=local(sub(p,(x,y,z)));d=local(n)
end=min((math.copysign(h,r)-q)/r for q,h,r in zip(o,[hx,hy,hz],d) if r)
inset=min(h-abs(q+r*(end+.12)/2) for q,h,r in zip(o,[hx,hy,hz],d))
print("ID 29 face",face,"center",p,"outward",n,"depth",depth)
print("exit from wall",end,"midpoint clearance to nearest face",inset)
rows={int(r['id']):r for r in csv.DictReader(open("crates/sky-world/src/battle/registry/registry.csv"))}
def segment(id,length,h0,h1,side=False):
 r=rows[id]
 u,v=float(r['ax']),float(r['az'])
 if side: u,v=-v,u
 a,b=float(r['x']),float(r['z'])
 x0,z0=a-length*u,b-length*v
 x1,z1=a+length*u,b+length*v
 y0,y1=(ground(x0,z0)+h0,ground(x1,z1)+h1) if side else (h0,h1)
 print(id,"street" if side else "high",tuple(round(v,4) for v in [x0,y0,z0,x1,y1,z1]))
 if side:
  ts=[0.,1.]
  for s,e in [(x0,x1),(z0,z1),(x0+z0,x1+z1)]:
   ts.extend((16*j-s)/(e-s) for j in range(math.floor(min(s,e)/16)+1,math.ceil(max(s,e)/16)))
  print("minimum clearance above triangulated grade",min(y0+(y1-y0)*t-ground(x0+(x1-x0)*t,z0+(z1-z0)*t) for t in ts))
 print("rubble proxy top",float(r["base"])+.5*min(13,max(.5,.16*float(r["height"]))))
segment(29,31.,1.12,3.,True)
segment(29,37.,29.886,29.886)
segment(74,-18.,60.,60.)
