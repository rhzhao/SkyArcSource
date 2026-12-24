# fp32 scalar check: street_contact per-box skip and near==0 gates are exact identity.
import numpy as np
f=np.float32; rng=np.random.default_rng(217)
def ss(a,b,x,rcp):
  d=f(b)-f(a); t=(f(x)-f(a))*(f(1)/d) if rcp else (f(x)-f(a))/d
  t=np.clip(t,f(0),f(1)); return t*t*(f(3)-f(2)*t)
def sat(x): return np.clip(x,f(0),f(1))
def box(p,b,hs,rcp,skip,acc):
  vis,pav,pla=acc
  above=f(p[1]-b[1]-hs[1]); below=f(b[1]-hs[1]-p[1])
  if skip and (above>=f(1.2) or below>=f(4)): return acc,1
  ang=b[3]; u=np.array([np.cos(ang),np.sin(ang)],f)
  q=np.array([p[0]-b[0],p[2]-b[2]],f)
  al=np.array([q@u, q@np.array([-u[1],u[0]],f)],f)
  gap=np.maximum(np.abs(al)-np.array([hs[0],hs[2]],f),f(0))
  edge=max(gap[0],gap[1])
  if skip and edge>=f(5): return acc,1
  w=(f(1)-ss(0,1.2,above,rcp))*(f(1)-ss(1,4,below,rcp))
  key=f((b[0]*f(.1721)+b[2]*f(.2941))%1)
  apron=f(3.85)+key*f(.78) if (hs[1]>6 or min(hs[0],hs[2])>10) else f(1.22)+key*f(.94)
  path=(f(1)-ss(apron-f(.25),apron+f(.31),edge,rcp))*w
  width=f(2.46)+key*f(.97); garden=(f(1)-ss(width-f(.38),width,edge,rcp))*w
  reach=np.clip(hs[1]*f(.49),f(1.65),f(4.99))
  l=np.sqrt(gap@gap)
  return (min(vis,f(1)-f(.61)*w*(f(1)-sat(l/reach))**2),max(pav,path),max(pla,garden*(f(.52)+f(.48)*key))),0
N=0;S=0;bad=0
for trial in range(4000):
  p=np.array([rng.uniform(-30,30),rng.uniform(-6,30),rng.uniform(-30,30)],f)
  boxes=[np.array([rng.uniform(-30,30),rng.uniform(-5,25),rng.uniform(-30,30),rng.uniform(0,6.3)],f) for _ in range(8)]
  sizes=[np.array([rng.uniform(1,14),rng.uniform(1,12),rng.uniform(1,14)],f) for _ in range(8)]
  for rcp in (0,1):
    A=(f(1),f(0),f(0));B=A
    for b,hs in zip(boxes,sizes):
      A,_=box(p,b,hs,rcp,0,A); B,s=box(p,b,hs,rcp,1,B); S+=s; N+=1
    if any(np.float32(x).tobytes()!=np.float32(y).tobytes() for x,y in zip(A,B)): bad+=1
print(f"street_contact boxes={N} skipped={S} ({S/N:.1%} of random synthetic boxes) mismatches={bad}")
# near gate thresholds
for fp,lo,hi in ((1.8,.4,1.8),(1.35,.18,1.35)):
  for x in np.nextafter(f(hi),f(9))*np.ones(1,f), f(hi), f(hi)*f(1.5):
    for rcp in (0,1): assert f(1)-ss(lo,hi,x,rcp)==0, (fp,x,rcp)
print("near==0 at and beyond fp thresholds: exact 0 (div and rcp forms)")
