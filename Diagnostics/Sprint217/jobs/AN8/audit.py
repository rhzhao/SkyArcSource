"""AN8 read-only review. Do not import patch modules or launch a client."""
from pathlib import Path
from hashlib import sha256
import ast
import math
import struct
import zlib

D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
P = D / 'phone217/src217'
F = D / 'stock/fleetfix/first'
O = D / 'jobs/ON8/cand2'
A = 'graphics/src/apple/'
def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def check(root, manifest):
    for row in manifest.read_text().splitlines():
        expected, rel, *_ = row.split()
        assert digest(root / rel) == expected, rel
        print(manifest.name, rel, expected)

manifest = {x.split('  ', 1)[1]: x.split('  ', 1)[0] for x in (D/'phone217/src.sha256').read_text().splitlines()}
for key in ('FleetFix/patch.py', 'ON8/patch.py', 'fleet_inject.py', 'fleet_inject.sh', 'fleet_second.sh'):
    print('script', key, digest(K/key))
check(F,F/'.fleetfix-applied')
check(O,O/'.on8-applied')

def edits(path):
    data = {}
    tree = ast.parse(path.read_text())
    for item in tree.body:
        if isinstance(item,ast.Assign) and item.targets[0].id.startswith(('R1_', 'R2_', 'B1_', 'B2_')):
            data[item.targets[0].id] = ast.literal_eval(item.value)
    return data

def derive(txt, data, names):
    for n in names:
        for old, new in data[n]:
            assert txt.count(old) == 1, n
            txt = txt.replace(old,new)
        txt += data.get(n+'_TAIL',data.get(n+'_TESTS',''))
    return txt

ff = edits(K/'FleetFix/patch.py')
original = F.parent/'on8-before-f32.py'
if not original.exists():
    original = K/'ON8/patch.py'
on = edits(original)
print('Original ON8',digest(original))
update=edits(K/'ON8/patch.py')
proposed={}
for p in sorted((O/A).rglob('*')):
    if not p.is_file():
        continue
    rel = str(p.relative_to(O))
    assert digest(P/rel) == manifest[rel]
    if p.suffix == '.rs':
        stem = p.stem.upper()
        first = derive((P/rel).read_text(),ff,[n for n in ('R1_'+stem,'R2_'+stem) if n in ff])
        assert first == (F/rel).read_text(), rel
        second = derive(first,on,[n for n in ('B1_'+stem,'B2_'+stem) if n in on])
        assert second == p.read_text(), rel
        changed=derive(first,update,[n for n in ('B1_'+stem,'B2_'+stem) if n in update])
        proposed[p.name]=changed
        if second != changed:
            import difflib
            print('Current patch reconstruction',rel,sha256(changed.encode()).hexdigest())
            print(''.join(difflib.unified_diff(second.splitlines(True),changed.splitlines(True),n=1)))
    else:
        assert digest(F/rel) == digest(p) == manifest[rel], rel
print('Apple files checked', sum(p.is_file() for p in (O/A).rglob('*')))
for dep in ('assets/atlas150/01.z','src/world.rs','src/world/kovik.rs','src/world/lighting/period.rs',
            'src/session.rs','shaders/common.wgsl','shaders/scene.wgsl','shaders/facade.wgsl','native_shaders.rs'):
    assert digest(F/'graphics'/dep)==manifest['graphics/'+dep], dep
print('Related inputs match phone217 manifest')
for a in ast.parse((K/'fleet_inject.py').read_text()).body:
    if isinstance(a,ast.Expr) and isinstance(a.value,ast.Call) and getattr(a.value.func,'id','')=='change':
        file, old, new = map(ast.literal_eval,a.value.args)
        assert (F/A/file).read_text().count(old)==(O/A/file).read_text().count(old)==1
        print('Injection anchor unique on first and cand2',file,old.strip())
for log in (D/'phone217/check-final-native.log',D/'phone217/check-final-orig.log', F.parent/'native.log', F.parent/'orig.log'):
    print(log.name, digest(log), next(l for l in log.read_text().splitlines() if l.startswith('test result:')).split('finished')[0])
print('fleetfix at inspection',sorted(p.name for p in F.parent.iterdir()))
second=F.parent/'second'
if second.is_dir():
    for p in sorted((O/A).rglob('*')):
        if p.is_file():
            assert digest(p)==digest(second/p.relative_to(O)),p.name
    print('second matches cand2 for all Apple files')
    for path in sorted(F.parent.glob('second*')):
        if path.is_dir() and path != second and (path/'.on8-applied').exists():
            print('Patch match',path.name,all((path/A/f).read_text()==data for f,data in proposed.items()))
    for log in sorted(F.parent.glob('second*-*.log')):
        print(log.name, digest(log))
        for line in log.read_text().splitlines():
            if any(word in line for word in ('error[','--> graphics/src/apple/scene.rs:1489','error: could not compile','test result:', 'test apple::on8','::on8_')):
                print(line)

# Decode just the referenced 1.2 MiB harbour packet. No image readback.
def f(v):
    return struct.unpack('<f',struct.pack('<f',v))[0]
def dot(x,y):
    v=[f(a*b) for a,b in zip(x,y)]
    return f(f(v[0]+v[1])+v[2])
def norm(v):
    return f(math.sqrt(dot(v,v)))
def unit(v):
    k=f(1/norm(v))
    return tuple(f(a*k) for a in v)
def sub(x,y):
    return tuple(f(a-b) for a,b in zip(x,y))
def cross(a,b):
    return tuple(f(f(a[(i+1)%3]*b[(i+2)%3])-f(a[(i+2)%3]*b[(i+1)%3])) for i in range(3))
raw=zlib.decompress((F/'graphics/assets/atlas150/01.z').read_bytes())
header,faces,nv,ni=struct.unpack_from('<8s3I',raw)
assert header==b'KOVIK005' and nv<1000000
o=20
lo=[math.inf]*3
hi=[-math.inf]*3
count=0
for face in range(faces):
    n, detail, kind=struct.unpack_from('3B',raw,o)
    o+=6
    x,y,z=struct.unpack_from('<3f',raw,o)
    if (detail,math.floor(f(x/448)),math.floor(f(z/448)))==(0,1,-8):
        for j in range(n):
            xyz=struct.unpack_from('<3f',raw,o+j*12)
            if face==5 and j==1:
                sample=face,j,xyz
            lo=list(map(min,lo,xyz))
            hi=list(map(max,hi,xyz))
            count+=1
    o+=12*n+(12 if 24<=kind<=27 else 0)
center=tuple(f(f(a+b)*.5) for a,b in zip(lo,hi))
r=f(norm(sub(hi,lo))*.5+f(.05))
cut=f(f(3500*f(1.35))+r)
sun=unit(tuple(map(f,(.63,.92,.42))))
right=unit(cross(tuple(-x for x in sun),(0.,1.,0.)))
up=cross(sun,right)
print('atlas150/01.z',digest(F/'graphics/assets/atlas150/01.z'),faces,nv,ni)
print('group 0,1,-8',count,lo,hi,center,r,'cutoff+r',cut)
print('Example only, scalar FP32 with rounded products and left-to-right sums. No GPU claim.',sample)
for h in (5600.,250.):
    origin=(768.,h,-3264.)
    def local(axis,pos):
        snapped=2*round(dot(axis,(768.,35.,-3264.))/2)
        return f(dot(axis,sub(pos,origin))+f(dot(axis,origin)-snapped))
    side=max(abs(local(axis,center)) for axis in (right,up))
    dist=norm(sub(center,origin))
    print('h',h,'distance',dist,'max abs side coordinate',side,'old',dist<=cut and side<=2048+r,
          'ON8',side<=2048+r,'sample light xy metres',tuple(local(axis,sample[2]) for axis in (right,up)))
