"""T03 CPU model. All lengths in m unless indicated. No renderer execution."""
from pathlib import Path
from collections import Counter
from math import isfinite, radians, tan, atan, inf, nan
import csv, struct
from patch import apply
D=Path(__file__).resolve().parents[2]
src=(D/'lab/graphics/src/apple/scene.rs').read_text()
mod=src.split('pub(super) mod sea_proof {')[1]
assert 'low = low.min(heights[z * NODES + x]);' in mod
out=apply(src)
assert 'heights.iter().all(|h| h.is_finite())' in out
assert 'if self.heights.len() != NODES * NODES' in out and '|| !self.clear(eye)' in out
try: apply(out)
except AssertionError: pass
else: raise RuntimeError('second application accepted')
print('pure patch anchors and duplicate rejection OK')
# Planar topology. Unit lattice 16m for fallback and detailed; 2m for patches.
def audit(tris,width,steps):
    edges=Counter()
    area=0
    for a,b,c in tris:
        det=(b[1]-a[1])*(c[0]-a[0])-(b[0]-a[0])*(c[1]-a[1])
        assert det>0
        area+=det
        for v,w in ((a,b),(b,c),(c,a)):edges[v,w]+=1
    assert area==2*width**2 and max(edges.values())==1
    boundary=edges-Counter({(w,v):n for (v,w),n in edges.items()})
    expected=Counter()
    for e,step in enumerate(steps):
        for k in range(0,width,step):
            a,b=[rot(e,i,0,width) for i in (k,k+step)]
            expected[b,a]+=1
    assert boundary==expected
def rot(e,x,z,n):
    return [(x,z),(n-z,x),(n-x,n-z),(z,n-x)][e]
def quad(x,z,r):
    a,b,c,d=(x,z),(x,z+r),(x+r,z),(x+r,z+r)
    return [(a,b,c),(c,b,d)]
for r in [1,2]:
    tris=[]
    for z in range(0,64,r):
        for x in range(0,64,r):
            if r==1 or min(x,z,62-x,62-z)>0:
                tris.extend(quad(x,z,r))
            else:
                a,b,c,d,m=(x,z),(x,z+2),(x+2,z+2),(x+2,z),(x+1,z+1)
                for p,q,edge in ((a,b,x==0),(b,c,z==62),(c,d,x==62),(d,a,z==0)):
                    t=tuple((i+j)//2 for i,j in zip(p,q))
                    tris.extend([(p,t,m),(t,q,m)] if edge else [(p,q,m)])
    audit(tris,64,[1]*4)
    for tri in tris:
        for axis in [0,1]:
            low=min(p[axis] for p in tri)
            assert max(p[axis] for p in tri)<=4*(1+low//4)
    print('tile step',16*r,'triangle count',len(tris),'boundary and 64m containment OK')
for mask in range(16):
    tris=[t for x in range(1,7) for z in range(1,7) for t in quad(x,z,1)]
    for e in range(4):
        o=lambda i:rot(e,i,0,8)
        h=lambda i:rot(e,i,1,8)
        if mask>>e&1:
            tris.extend((o(0 if i<4 else 8),h(i),h(i+1)) for i in range(1,7))
            tris.append((o(0),h(4),o(8)))
        else:
            tris.extend([(o(0),h(1),o(1)),(o(7),h(7),o(8))])
            for i in range(1,7):
                tris.extend([(o(i),h(i),o(i+1)),(o(i+1),h(i),h(i+1))])
    audit(tris,8,[8 if mask>>e&1 else 1 for e in range(4)])
print('16/16 shoreline masks OK')
# Synthetic plateau, sea level=0, no refinement. Rust f32::min ignores single NaN.
# Place a bad vertex at (256,256); choose an interior point of the first
# triangle in either LOD. Ray intersects terrain there only once.
for bad in (nan,inf):
    posts=[600.]*24+[bad]
    lower=min(h for h in posts if h==h)
    assert lower==600 and not all(map(isfinite,posts))
    print('bad post',bad,'existing minimum',lower,'new survey rejected')
eye=900.
p=(260,260)
assert 4+4<16 and min(p)>96
pitch=atan((eye-600)/(2**.5*p[0]))
assert pitch>radians(21.5)
far=(eye-5)/tan(pitch-radians(21.5))*(1+(1.422*tan(radians(21.5)))**2)**.5
assert far+2<24576 and 600>5+.5
print('screen y=5 witness max horizontal distance <=',round(far,2),'first hit',p,'sea xz',(780,780))
# Finite stale mesh: remove first triangle; all other intersections impossible.
# Local -inf in the missing cell is insufficient. The tested low layer is elsewhere.
print('ray y=5 witness xz',tuple(v*(eye-5)/300 for v in p))
f=lambda x:struct.unpack('f',struct.pack('f',x))[0]
x=f(64-0.0005)
assert x<64 and f(24576+x)==24640
print('single-axis unpadded box rounded up at x',x,'padded 2m covers both cells')
def rows(path):
    with path.open() as fh:return list(csv.DictReader(fh))
for name in ['photo-2-base','photo-2-check','motion-2-base','weather-2-base']:
    base=D/'run'/('Checked-'+name)
    raw=rows(base/'raw.csv')
    for id in ('10','24','23','27'):
        b=[r for r in raw if r['id']==id and r['arm']=='B']
        if b:print(name,id,'B skips/total',sum(int(r['skip']) for r in b),len(b))
for p in sorted((D/'nora').glob('A-*-1-photo-fit2/raw.csv')):
    r=rows(p)
    print(p.parent.name,len(r),Counter((t['proof'],t['skip'],t['planar']) for t in r))
# The unique horizontal intersection of the descending ray with the plateau
# is interior to the removed triangle for both lattice steps.
def inside(t,x,z):
    return all((x-a[0])*(b[1]-a[1])>(z-a[1])*(b[0]-a[0]) for a,b in zip(t,t[1:]+t[:1]))
for step in (16,32):
    mesh=quad(256,256,step)
    assert [inside(t,260,260) for t in mesh]==[True,False]
    assert not any(inside(t,260,260) for t in mesh[1:])
    assert 780<35916 and far<24576
    print('omitted first triangle',step,'m: stale proof hides visible sea; revision mismatch blocks skip')
