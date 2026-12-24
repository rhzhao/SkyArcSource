"""Offline K06 projection and aggregate differences only; never edits an image.
Fixed six poses, full-detail geometry. Planar shadows are a search region, not
an assertion of caster selection or visibility. No renderer calls or GPU.
"""
from common import *
import struct,zlib,math,functools
import numpy as np
from PIL import Image
ROOT=D/'packages/dry222a/proof/src/graphics'
ASSET=ROOT/'assets/atlas152/06.z'
CLIENT=ROOT/'src/world/dyn219.rs'
CAM=ROOT/'src/apple/dyn219.rs'
LIGHT=ROOT/'src/world/lighting/period.rs'
CASES=D/'jobs/CORE/R4dyn/C05/evidence/views.json'
SIZE=(2853,2007)
W,H=SIZE
ORIGIN=np.array([-7780.,816.,4410.])
OFFS=np.array([[0.,0.,0.],[60.,0.,25.],[400.,0.,-300.]])
SUN=np.array([[.63,.92,.42],[-.46,.162,-1.]])
NAMES=('old_front','old_back','move_front','move_back','rebuild_front','rebuild_back')
SHAS=['4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3','8daa8e52fdceebf617df5447696fa720546f4a1cd3300212367ce0e680512f4a','6c20cf128bfbad1837980b6997b469a72f216695f9e84b421284f5e3b766e0f5']
def authorize():
 for path,h in zip([ASSET,CLIENT,CAM],SHAS):require(sha(path)==h,'different frozen material')
 require('0.63, 0.92, 0.42' in LIGHT.read_text() and '-0.46, 0.162, -1.' in LIGHT.read_text(),'sun constants')
@functools.lru_cache(maxsize=1)
def extract():
 authorize()
 blob=zlib.decompress(ASSET.read_bytes())
 ident,count,nv,ni=struct.unpack_from('<8sIII',blob)
 require(ident==b'KOVIK005' and count>467098,'unknown district')
 pos=20;faces=[];paint=[];material=[];levels=[];keys=0
 for number in range(467099):
  if number==465473:left=pos
  m,level,k,r,g,b=struct.unpack_from('6B',blob,pos)
  require(m in (3,4) and level<4,'face layout')
  if number>=465473:
   verts=np.frombuffer(blob,'<f4',m*3,pos+6).reshape((m,3)).astype(float)
   active=(k,r,g,b)==(0,174,128,106);keys+=active
   for corner in range(1,m-1):
    faces.append(verts[[0,corner,corner+1]]);paint.append(active);material.append(k);levels.append(level)
  pos+=6+12*(m+int(24<=k<=27))
 h=0xcbf29ce484222325
 for v in blob[left:pos]:h=((h^v)*0x100000001b3)&0xffffffffffffffff
 require(h==0x12290b54ac5ee058 and keys==448 and len(faces)==3245,'wrong K06')
 V=np.asarray(faces)
 require(np.isfinite(V).all() and list(np.bincount(levels))==[843,2222,180],'geometry')
 return V,np.array(paint),np.asarray(material),np.array(levels)
def camera(i):
 c=load(CASES)['views'][i]
 require(c['id']==f'DYN-{i+1:02}'and c['site']==('old','near','far')[i//2]and c['side']==('front','back')[i%2],'wrong order')
 def read(name):return np.asarray(struct.unpack('>3f',bytes.fromhex(''.join(c['bits'][name]))))
 E=read('eye');T=read('target')
 require(abs(np.linalg.norm(T-E)-70)<.001,'pose length')
 forward=(T-E)/np.linalg.norm(T-E)
 right=np.cross(forward,[0,1.,0]);right/=np.linalg.norm(right)
 up=np.cross(right,forward)
 return E,T,np.array([right,up,forward]).T
def eye_coords(v,i):
 E,T,axes=camera(i)
 return (v-E)@axes
def project(P):
 require(np.all(P[...,2]>0.55),'clipping needed')
 return P[...,:2]/P[...,2,None]*np.array([1,-1])*(H*.5/math.tan(math.radians(21.5)))+np.array([W/2,H/2])
def logged(P,f):
 mat=np.array(f['vp'],float).reshape(4,4).T;eye=np.array(f['origin'],float)
 require(np.isfinite(mat).all() and np.array_equal(eye,ORIGIN),'vp/origin')
 c=(P-eye)@mat[:,:3].T+mat[:,3]
 require(np.all(c[...,3]>c[...,2]) and np.all(c[...,2]>0),'depth')
 return (c[...,:2]/c[...,3,None]*np.array([1,-1])+1)*np.array([W/2,H/2])
def clip(poly,axis,sign,edge):
 if len(poly)==0:return []
 a=poly[-1];p=sign*(a[axis]-edge);out=[]
 for b in poly:
  q=sign*(b[axis]-edge)
  if (p>=0)!=(q>=0):out.append(a+(b-a)*(p/(p-q)))
  if q>=0:out.append(b)
  p=q;a=b
 return out
def shadow(tri,i,period):
 # Clip caster to the reference plane, project along minus sun direction,
 # clip the result to the near plane. No claim about the actual ground far away.
 T=SUN[period];above=clip(tri,1,1,22.)
 if len(above)<3:return ()
 above=np.array(above)
 floor=above-(above[:,1:2]-22.)*T/T[1]
 P=eye_coords(floor,i)
 poly=clip(P,2,1,.55001)
 if len(poly)<3:return ()
 px=project(np.array(poly))
 return [(px[0],px[j],px[j+1]) for j in range(1,len(px)-1)]
def samples(a,b,c):
 # Test pixel centres with barycentrics; this is not a Metal top-left test.
 x0=max(0,math.ceil(min(a[0],b[0],c[0])-.5));x1=min(W,math.floor(max(a[0],b[0],c[0])-.5)+1)
 y0=max(0,math.ceil(min(a[1],b[1],c[1])-.5));y1=min(H,math.floor(max(a[1],b[1],c[1])-.5)+1)
 if x1<=x0 or y1<=y0:return
 u=b-a;v=c-a;det=u[0]*v[1]-u[1]*v[0]
 if abs(det)<1e-9:return
 dx=np.arange(x0,x1)[None,:]+.5-a[0]
 for start in range(y0,y1,96):
  stop=min(y1,start+96)
  dy=np.arange(start,stop)[:,None]+.5-a[1]
  p=(v[1]*dx-v[0]*dy)/det;q=(u[0]*dy-u[1]*dx)/det
  yield (slice(start,stop),slice(x0,x1)),p,q,(p>=0)&(q>=0)&(p+q<=1)
def counts(m):return int(m.sum())
def erosion(m,d):
 x=m.copy()
 for _ in range(d):
  z=np.zeros_like(m);z[1:-1,1:-1]=x[1:-1,1:-1]&x[:-2,:-2]&x[2:,:-2]&x[:-2,2:]&x[2:,2:]&x[:-2,1:-1]&x[2:,1:-1]&x[1:-1,:-2]&x[1:-1,2:]
  x=z
 return x
def signature(m):return digest(np.packbits(m).tobytes())
def masks(i):
 V,paint,materials,lod=extract();tris=(V+OFFS[i//2]).astype('f4').astype(float); P=eye_coords(tris,i);pts=project(P)
 require(pts.min()>0 and np.all(pts.max(axis=(0,1))<[W,H]),'cropped')
 nearest=np.zeros((H,W),float)
 target=np.zeros((H,W),bool)
 for k,tri in enumerate(pts):
  iz=1/P[k,:,2]
  for box,p,q,inside in samples(*tri):
   inv=(1-p-q)*iz[0]+p*iz[1]+q*iz[2]
   wins=inside&(inv>=nearest[box])
   nearest[box][wins]=inv[wins]
   target[box][wins]=paint[k]
 body=nearest>0;core=erosion(body,4);near=~erosion(~body,4)
 near[:4,:]=False;near[-4:,:]=False;near[:,:4]=False;near[:,-4:]=False
 pcore=erosion(target,2)&core
 shadow_set=[]
 for period in range(2):
  coverage=np.zeros_like(body)
  for t in tris:
   for tri in shadow(t,i,period):
    for box,p,q,inside in samples(*tri):coverage[box]|=inside
  shadow_set.append(coverage&~near)
 return tris,pts,body,core,pcore,shadow_set
def row(i,m):
 tris,pts,mask,core,paint,sh=m
 l,t=pts.min(axis=(0,1));r,b=pts.max(axis=(0,1))
 return dict(id=f'DYN-{i+1:02}',pose=NAMES[i],x_min=round(l,3),y_min=round(t,3),x_max=round(r,3),y_max=round(b,3),
             projected=counts(mask),interior=counts(core),paint=counts(paint),day_flat=counts(sh[0]),dusk_flat=counts(sh[1]),
             mask_digest=signature(mask),interior_sha=signature(core),paint_sha=signature(paint),day_flat_sha=signature(sh[0]),dusk_flat_sha=signature(sh[1]))
def predict(out):
 require(not out.exists(),'new output only');out.mkdir(parents=True)
 data=[]
 for i in range(6):
  x=row(i,masks(i));print(*list(x.values())[:11],flush=True);data.append(x)
 output(out/'expected.csv',data)
 put(out/'plan.json',dict(at=now(),scope='Nominal coordinates only, not observed pixels',inputs={str(p):sha(p)for p in (ASSET,CLIENT,CAM,LIGHT,CASES)},reader=sha(Path(__file__)),table=sha(out/'expected.csv')))
