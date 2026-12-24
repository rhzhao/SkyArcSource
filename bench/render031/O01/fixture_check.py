"""O01 CPU-only design check of the correctness fixture (mirrors meter.rs check_* code in f32/f64).
Usage: TMPDIR=<D/jobs/O01/tmp> python3 -I -B fixture_check.py   (prints a table; writes nothing)."""
import numpy as np
N=1<<18; BOUND=np.float32(2.36); BIAS=np.float32(0.11)
STD=[(0.02,0.02),(0.98,0.02),(0.5,0.98)]; ALT=[(0.06,0.04),(0.97,0.10),(0.44,0.97)]
def f(x):return np.float32(x)
TYPES={0:[],1:[(STD,0.)],2:[(STD,0.)]*2,3:[(STD,0.)]*3,4:[(STD,-0.3),(STD,-0.15),(STD,0.)],
 5:[(STD,-0.0025),(STD,-0.0015),(STD,0.)],6:[(STD,0.),(ALT,0.)],7:[(STD,0.),(STD,1.90)],8:[(STD,0.),(STD,1.88)],9:[(STD,-0.40)]}
def scatter(i):return ((i.astype(np.uint64)*2654435761+0x3abc91)&0xffffffff).astype(np.uint32)&np.uint32(N-1)
def mix64(z):
 z=(z+np.uint64(0x9e3779b97f4a7c15))
 z=(z^(z>>np.uint64(30)))*np.uint64(0xbf58476d1ce4e5b9); z=(z^(z>>np.uint64(27)))*np.uint64(0x94d049bb133111eb); return z^(z>>np.uint64(31))
def rays(spread):
 i=np.arange(N,dtype=np.uint32); j=scatter(i) if spread else i
 c=j&4095; s=j>>12
 with np.errstate(over='ignore'): h=(mix64(j.astype(np.uint64)^np.uint64(0x5eed0171))&np.uint64(0xffffffff)).astype(np.uint32)
 tx=(c&63).astype(np.float32)+f(.5)+((s&7).astype(np.float32)-f(3.5))*f(.016)
 ty=(c>>6).astype(np.float32)+f(.40)+(((s>>3)&7).astype(np.float32)-f(3.5))*f(.016)
 if spread: ox=((h&15).astype(np.float32)-f(7.5))*f(.008); oy=(((h>>4)&15).astype(np.float32)-f(7.5))*f(.008)
 else: ox=np.full(N,f(.03));oy=np.full(N,f(.05))
 l=np.sqrt(ox*ox+oy*oy+f(4)); up=s==63
 dz=np.where(up,f(2)/l,-f(2)/l).astype(np.float32)
 return c,up,np.stack([tx-ox,ty-oy,np.full(N,f(2))]).astype(np.float64),np.stack([ox/l,oy/l,dz]).astype(np.float64)
def margin(tri,u,v,x,y):
 p=[(u+f(a),v+f(b)) for a,b in tri]; p=[(np.float64(np.float32(a)),np.float64(np.float32(b))) for a,b in p]
 area=(p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0]); s=np.sign(area); m=np.full(x.shape,np.inf)
 for k in range(3):
  a=p[k];b=p[(k+1)%3];ex=b[0]-a[0];ey=b[1]-a[1];m=np.minimum(m,(ex*(y-a[1])-ey*(x-a[0]))*s/np.hypot(ex,ey))
 return m
for spread in (False,True):
 c,up,o,d=rays(spread); cx=(c&63).astype(np.float64); cy=(c>>6).astype(np.float64); typ=((c&63)+7*(c>>6))%10
 print('spread' if spread else 'coherent', 'minimum |dz| %.6f'%np.abs(d[2]).min())
 for t,faces in TYPES.items():
  sel=(typ==t); amb=0; counts={}
  ents=np.zeros(N,int); mins=[]
  for k,(tri,z) in enumerate(faces):
   zz=np.float64(np.float32(z)); tt=(zz-o[2])/d[2]; px=o[0]+tt*d[0]; py=o[1]+tt*d[1]
   # stays in own cell with margin, so neighbour lookup cannot add faces
   inside_cell=(px-cx>0.05)&(px-cx<0.95)&(py-cy>0.05)&(py-cy<0.95)
   m=margin(tri,cx,cy,px,py)
   ok=sel&(tt>0)&~up
   assert inside_cell[ok].all(),(t,k)
   amb+=int((ok&(np.abs(m)<1e-4)).sum())
   band=ok&((np.abs(tt-np.float64(BIAS))<1e-4)|(np.abs(tt-np.float64(BOUND))<1e-4)); amb+=int(band.sum())
   valid=ok&(m>=1e-4)&(tt>=np.float64(BIAS))&(tt<=np.float64(BOUND))
   ents+=valid; mins.append(float(m[ok].min()) if ok.any() else None)
   counts[k]=(int(valid.sum()), round(float(tt[ok].min()),5) if ok.any() else None, round(float(tt[ok].max()),5) if ok.any() else None)
  e=sorted(set(ents[sel&~up].tolist()))
  print(f' type {t}: rays {int((sel&~up).sum())}+up {int((sel&up).sum())} entries/ray {e} ambiguous {amb} min-margin {[None if v is None else round(v,4) for v in mins]} faces {counts}')
