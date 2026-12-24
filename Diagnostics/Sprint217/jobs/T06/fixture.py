"""CPU contract model, synthetic terrain only. No GPU or engine calls."""
import csv, itertools, math, hashlib
from pathlib import Path
from math import sin,cos,tan,radians,floor,isfinite
D=Path(__file__).resolve().parents[2]
F=D/'frozen/graphics/src/apple'
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
for path,tokens in [
 (F/'route.rs',['-8110. + 165. * t','-5040. - 246. * t','-1170. - 184. * t','Vec3::Z * 36.','43f32']),
 (F/'../world/lighting/period.rs',['start: 540.', 'end: 1050.']),
 (K/'SEA/patch.py',['low.min(heights','h + 0.5','xz + lo - 2.','LEVELS: usize = 8','WAVE: f32 = 3.5']),
 (D/'lab/graphics/src/apple/route/nora.rs',['150, 264, 429, 492','39f32']),
 (D/'nora/fit2.csv',['cx,cy,cz'])]:
    b=path.read_bytes()
    assert all(t in b.decode() for t in tokens)
    print(path,hashlib.sha256(b).hexdigest())

def cameras():
    for tag,x,y,z,yaw,pitch in [('10/24/38/52',-8110+165*2,816,4410,84,12),
            ('09/23/37/51',6620,2620,-5040-246*2.5,-10,22),
            ('13/27/41/55',2910,580,-1170-184*2.5,-8,22)]:
        a,b=map(radians,(yaw,pitch))
        yield tag,x-36*cos(b)*sin(a),y+36*sin(b),z+36*cos(b)*cos(a),a,b
    with (D/'nora/fit2.csv').open() as src:
        rows=list(csv.DictReader(src))
    for n in (150,264,429,492):
        r=rows[240+4*n]
        assert abs(float(r['t'])-n/30)<1e-5
        yield 'Nora'+r['number'],*(float(r[k]) for k in ('cx','cy','cz')),radians(float(r['yaw'])),radians(float(r['pitch']))

def cells(x,z,r=2):
    return {(i,j) for i in range(floor((x-r)/64),floor((x+r)/64)+1)
                  for j in range(floor((z-r)/64),floor((z+r)/64)+1)}
def bounds(posts,refined=False,seam=True):
    if not seam or refined or len(posts)!=25 or not all(map(isfinite,posts)) or min(posts)<=8:
        return -math.inf
    return min(posts)
def parents(leaf):
    out=set()
    for x,z in leaf:
        i,j=x+384,z+384
        for level in range(1+(768-1).bit_length()):
            out.add((level,i>>level,j>>level))
    return out
for tag,x,y,z,a,b in cameras():
    # One center ray, third intermediate level from bottom. Terrain R consists
    # of complete 64m cells, 16m ramp outside the perimeter, flat -20 elsewhere.
    h=5+(y-45)*(3/7)**1.5
    dist=(y-h)/tan(b)
    X,Z=x+dist*sin(a),z-dist*cos(a)
    behind=(x+y/tan(b)*sin(a),z-y/tan(b)*cos(a))
    R=cells(X,Z)
    assert dist>260 and (y-3.5)/tan(b)<35916 and not cells(*behind).intersection(R)
    assert not cells(x,z,96).intersection(R)
    def prove(world):
        return min(bounds(world.get(c,[-20]*25)) for c in R)>h+.5
    old={c:[h+15]*25 for c in R}
    assert prove(old) and not prove({})
    # First crossing guaranteed before water, complete deletion removes it.
    assert h>3.5 and h+15<y
    moved={(i+6,j) for i,j in R}
    swept={(i+s,j) for i,j in R for s in range(7)}
    assert swept-(R|moved)
    assert parents(swept)-parents(R|moved)
    assert not prove({c:[h+15]*25 for c in moved})
    halo={(i+u,j+v) for i,j in swept for u in (-1,0,1) for v in (-1,0,1)}
    assert len(halo)==27
    assert (10,0,0) in parents(halo)
    print(tag,'eyeY %.2f h %.2f R'% (y,h),sorted(R),'seaXZ %.2f %.2f'%behind,
        'sweep',len(swept),'halo',len(halo),'inclParents',len(parents(halo)),'planeHeightGate',y<1050)
    assert (y>=1050)==('23' in tag)

# NaN can be silently ignored by minNum, leaving a false certificate.
bad=[200.]*25
bad[12]=math.nan
assert min(v for v in bad if not math.isnan(v))==200 and bounds(bad)==-math.inf
assert bounds([200]*25,refined=True)==bounds([200]*25,seam=False)==-math.inf
assert len(cells(0,0,0))==1 and len(cells(0,0,1e-6))==4
print('invalid post, shore, seam, shared corner controls PASS')

# Synthetic groups identify atomic barrier units, not actual Metal objects.
parts=('raster','relief_cover','shadow_GI','mirror_glass','rt_mesh','hit_table')
def full(epoch,exists,lod):
    return {p:(epoch,lod,'R' if exists else 'background',p) for p in parts}
class Gate:
    def __init__(self):
        self.live=full(0,True,32)
        self.expected=self.live
    def request(self,exists,lod):
        self.expected=full(self.expected['raster'][0]+1,exists,lod)
        self.pending={}
        return self.expected
    def finish(self,p,payload):
        if self.live==self.expected or payload!=self.expected[p]: return False
        self.pending[p]=payload
        return True
    def boundary(self):
        if self.pending==self.expected:
            self.live=self.pending.copy()
            self.pending={}
        return self.live
count=0
for order in itertools.permutations(parts):
    gate=Gate()
    initial=gate.live
    delete=gate.request(False,32)
    gate.finish('raster',delete['raster'])
    undo=gate.request(True,32)
    assert undo!=initial and gate.boundary()==initial
    fine=gate.request(True,16)
    redo=gate.request(False,16)
    for i,p in enumerate(order):
        for stale in (delete,undo,fine,initial):
            assert not gate.finish(p,stale[p])
        assert gate.boundary()==initial
        assert gate.finish(p,redo[p])
        assert gate.boundary()==(initial if i<5 else redo)
    for p in parts:
        assert not gate.finish(p,undo[p])
    assert gate.boundary()==redo and initial['rt_mesh'][2]=='R'
    back=gate.request(True,16)
    for p in parts:
        assert gate.finish(p,back[p])
    assert gate.boundary()==back
    count+=1
print('orders',count,'PASS, old jobs rejected, whole-frame barrier + rollback under new epoch')
