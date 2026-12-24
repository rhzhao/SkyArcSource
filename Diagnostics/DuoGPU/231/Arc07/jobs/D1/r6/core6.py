"""Arc07 D1 R6. Standard-library scalar operations only, no application dependencies."""
import os,sys,csv,hashlib,math,struct,itertools,zlib,json
from collections import Counter,defaultdict
from pathlib import Path
from functools import lru_cache
HERE=Path(__file__).resolve().parent
R5=HERE.parent/'r5'
ARC=HERE.parents[2]
M=ARC/'maclab'
N=ARC/'tools/norm6'
W,H=1536,1081
RUNS=('n62-N','n63-C','n64-N')
ARMS=('n62-N','n64-N')
FRAME=558
FOUR=tuple(range(4))
PAIRS=tuple(itertools.combinations(FOUR,2))
GROUPS=('diagonal','diagonal_plus_other','other_edge','inside')
FIRST=(238392,238395,238440,238443)
PARENT={i:i-i%6 for i in FIRST}
R5SHA='6302ae985da4df8ef124dfa721a2643eefb3d08082851ae67d47216ebb64eb93'
LOCKSHA='8047168795854c696db6945175d0a153c803b42215ee87c075ac419e7258e90d'
SCOPE_SHA='96602c03c28326867e0fc84bfe088a471d24c1292cf522ecf1d61899434e03d9'
SHADER='e7d52e52aae3c51d2998e56f353fec8865b87b0b3ecc95bad13e83dc6b1eb19d'
BASE='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
PINS={}
def guard():
    assert __debug__ and sys.dont_write_bytecode
    assert HERE==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r6')
    assert Path(os.environ['TMPDIR']).resolve()==HERE/'tmp'
    assert Path.cwd().parent==HERE
def sha(path):
    h=hashlib.sha256()
    with path.open('rb')as f:
        for v in iter(lambda:f.read(262144),b''):h.update(v)
    name=path.relative_to(ARC).as_posix()
    assert PINS.setdefault(name,h.hexdigest())==h.hexdigest()
    return h.hexdigest()
def keep(name):
    with open(name,'x')as f:
        for k,v in sorted(PINS.items()):print(v,'',k,file=f)
def manifest(p,expected=None):
    v=sha(p)
    if expected:assert v==expected,p.name
    d={}
    for line in p.read_text().splitlines():
        digest,k=line.split('  ',1)
        assert len(digest)==64 and not Path(k).is_absolute() and '..' not in Path(k).parts
        assert k not in d
        d[k]=digest
    return d
def rows(p):
    with Path(p).open()as f:return list(csv.DictReader(f))
def put(p,names,rs):
    with open(p,'x',newline='')as stream:
        out=csv.writer(stream,lineterminator='\n')
        keys=names.split();assert len(keys)==len(set(keys))
        out.writerow(keys)
        for r in rs:
            r=list(r);assert len(r)==len(keys),(p,r,len(r),len(keys))
            out.writerow(r)
def ints(r,fields):return tuple(int(r[k])for k in fields.split())
def xy(r):return ints(r,'x y')
def block(q):return q[0]&~1,q[1]&~1
def lane(q):return q[0]%2+2*(q[1]%2)
def corners(p):return [(p[0]+k%2,p[1]+k//2)for k in FOUR]
def order(q):return q[1],q[0]
def sortedq(qs):return sorted(qs,key=order)
def vf(v):return struct.unpack('<f',struct.pack('<f',v))[0]
def uf(i):return struct.unpack('<f',struct.pack('<I',i))[0]
def fu(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def posorder(u):return (0xffffffff-u)if u>>31 else(0x80000000+u)
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def scale(a,s):return tuple(v*s for v in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def norm(a):return math.sqrt(dot(a,a))
def unit(a):return scale(a,1./norm(a))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def oriented(n,p):return scale(n,-1.)if dot(n,p)>0. else n
def dot32(a,b):
    v=0.
    for x,y in zip(a,b):v=vf(v+vf(x*y))
    return v
def area(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def distance(p,a,b):
    d=sub(b,a);x=sub(p,a);t=min(1.,max(0.,dot(x,d)/dot(d,d)))
    return norm(sub(x,scale(d,t)))
def plane(a,b,c):
    # Dyadic f32 coordinates become exact integers after common scaling.
    d=max(t.as_integer_ratio()[1]for v in (a,b,c)for t in v)
    x,y,z=(tuple(int(t*d)for t in v)for v in (a,b,c))
    n=cross(sub(y,x),sub(z,x));k=(*scale(n,d),-dot(x,n));den=math.gcd(*k)
    den=den if next(a for a in k if a)>0 else -den
    return tuple(x//den for x in k)
def decode(k):
    if k==0:return (None,None,None,None)
    return k>>19&31,(k&524287)*3,k>>24&127,k>>31
def printable(k):
    a,b,c,_=decode(k)
    return f'{a}/{b}/{c}'if k else ''
def qualify(k):
    a,b,c,_=decode(k)
    return b if a==7 and b in FIRST and c==32 else None
def classify(keys):
    assert len(keys)==4
    targets=[qualify(x)for x in keys]
    unique=set(t for t in targets if t is not None);outside=None in targets
    if not unique:return 'absent'
    if len({PARENT[k]for k in unique})!=1:return 'both_rectangles'
    if len(unique)==2:return 'diagonal_plus_other'if outside else'diagonal'
    return 'other_edge'if outside else'inside'
def normal(dx,dy,p):
    c=cross(dy,dx)
    return oriented(scale(c,1./math.sqrt(max(1.e-18,dot(c,c)))),p)
def footprint(dx,dy):return max(.01,norm([abs(x)+abs(y)for x,y in zip(dx,dy)]))
def axes(a,b,c):return tuple(tuple(k)for k in zip(a,b,c))
def fixture_setup():
    assert sha(M/'round6-preregister.md')==SCOPE_SHA
    pre=manifest(M/'normal6-lock.sha256',LOCKSHA)
    for name in ('tools/norm6/witness.metal','tools/norm6/main.rs','work/labw3/graphics/src/apple/scene.rs','work/labw3/graphics/src/apple/review.rs','work/labw3/graphics/src/apple/witness.metal','work/labw3/graphics/src/apple/bench219/F/daylight.metal'):
        assert sha(ARC/name)==pre[name],name
    source=(N/'witness.metal').read_text()
    assert source.count('n6.key |= 0x80000000u;')==1
    assert source.count('n6.key=(w_base.x << 19u) | (w_base.y+w_prim) | (mat<<24u);')==2
    for s in ('n6.local_p=as_type<metal::uint3>(p_36);','n6.ddx=as_type<metal::uint3>(_e4);','n6.ddy=as_type<metal::uint3>(_e3);','n6.result=as_type<metal::uint3>(_e22);','n6.footprint=as_type<uint>(footprint_1);','n6.paint_w=as_type<uint>(s_22.paint.w);','metal::cross(_e3, _e4)'):
        assert s in source
    assert 'let base=[page as u32,ix.start/3];'in(ARC/'work/labw3/graphics/src/apple/scene.rs').read_text()
    pins=manifest(R5/'handoff.sha256',R5SHA)
    for n in ('detail/quad_lanes.csv','detail/quad_cells.csv','detail/local_vertices.csv','detail/edges.csv','detail/quad_changes.csv','stage/view_check.csv','stage/points.csv','stage/expected_f.csv','stage/formal_index.csv','stage/byte_check.csv','stage/active.csv','stage/old_inputs.csv','stage/geo.csv'):
        assert sha(R5/n)==pins[n],n
    return pins
@lru_cache(maxsize=1)
def expected_draws():
    return [ints(row,'page first_index end_index index_bytes')for row in rows(R5/'stage/expected_f.csv')if int(row['serial'])==FRAME]
def load_geometry(save=False):
    guard();pins=fixture_setup()
    prior=R5/'detail';lanes=rows(prior/'quad_lanes.csv');oldcells=rows(prior/'quad_cells.csv')
    assert all(int(p['serial'])==558 for p in lanes+oldcells)
    cells={ints(p,'x0 y0'):p for p in oldcells}
    corners0={xy(p):p for p in lanes};target={q:r for q,r in corners0.items()if r['target']=='1'}
    assert len(target)==258 and len(cells)==71 and len(corners0)==284
    i02={xy(p)for p in rows(R5/'stage/points.csv')if p['serial']=='558'and p['family']=='repeat'}
    hist=rows(prior/'quad_changes.csv')
    w37={xy(p)for p in hist};w8={xy(p)for p in hist if p['color']=='1'}
    assert len(i02)==6 and len(w8)==8 and len(w37)==37 and i02<w8<w37<set(target)
    groups=Counter();occ=Counter()
    for k,r in cells.items():
        qq=corners(k)
        assert all(corners0[q]['actual']==r[j]for q,j in zip(qq,'tl tr bl br'.split()))
        assert all(corners0[q]['group']==r['group']and int(corners0[q]['lane'])==lane(q)for q in qq)
        assert sum(int(q in w8)<<lane(q)for q in qq)==int(r['color_mask'])
        assert sum(int(q in w37)<<lane(q)for q in qq)==int(r['trace_mask'])
        assert sum(int(q in i02)<<lane(q)for q in qq)==int(r['historical_mask'])
        groups[r['group']]+=1
        occ[r['group']]+=sum(q in target for q in qq)
    assert tuple(groups[i]for i in GROUPS)==(12,1,12,46)
    assert tuple(occ[i]for i in GROUPS)==(48,2,24,184)
    v=next(r for r in rows(R5/'stage/view_check.csv')if r['serial']=='558')
    eye=tuple(vf(float(v[k]))for k in ('eye_x','eye_y','eye_z'))
    origin=tuple(vf(float(v[k]))for k in ('px','py','pz'))
    vp=struct.unpack('>16f',bytes.fromhex(v['vp_f32_hex']))
    vertices=defaultdict(list);screen={};s32={};world={};locals0={}
    assert expected_draws()[3]==(7,170763,745392,4)
    for row in rows(prior/'local_vertices.csv'):
        page,draw,k,prim,offset,index,j=ints(row,'page draw0 first primitive0 byte_offset lane vertex')
        assert page==7 and draw==3 and prim*3+170763==k and offset==4*k and k in FIRST
        raw=struct.unpack('<11f',bytes.fromhex(row['raw_bytes']));packed=struct.unpack('<3f4bf2h',bytes.fromhex(row['packed_bytes']))
        p=raw[:3]
        assert p==packed[:3]and packed[3:7]==(0,0,0,32)and raw[9:]==(32.,3.5)
        rel=tuple(map(vf,sub(p,origin)));local=tuple(map(vf,sub(rel,eye)))
        clip=tuple(dot(vp[a::4],(*rel,1.))for a in range(4));assert clip[3]>0
        st=((clip[0]/clip[3]+1.)*W/2,(1.-clip[1]/clip[3])*H/2)
        assert abs(st[0]-float(row['proj_x']))<1.e-8 and abs(st[1]-float(row['proj_y']))<1.e-8
        assert len(vertices[k])==index
        c32=tuple(dot32(vp[a::4],(*rel,1.))for a in range(4))
        s32[j]=((c32[0]/c32[3]+1.)*W/2,(1.-c32[1]/c32[3])*H/2)
        vertices[k].append(j);screen[j]=st;world[j]=p;locals0[j]=(local,clip[3])
    edges={};faces={}
    for f in FIRST[::2]:
        a,b=vertices[f],vertices[f+3]
        def planeof(j):return plane(*(world[v0]for v0 in j))
        p=planeof(a);assert p==planeof(b)and p[1]==0
        repeated=Counter(tuple(sorted((u,v0)))for t in (a,b)for u,v0 in zip(t,t[1:]+t[:1]))
        inside=[k for k,n in repeated.items()if n==2];outside=[k for k,n in repeated.items()if n==1]
        assert len(inside)==1 and len(outside)==4
        edges[f]=inside[0],outside
        faces[f]=unit(p[:3])
    fixture=[];pos={};centers=Counter()
    for q in sortedq(target):
        r=target[q]
        a,k,c=map(int,r['actual'].split('/'));assert a==7 and c==32 and k in FIRST and r['cpu']==r['actual']
        f=PARENT[k];centers[k]+=1
        assert (q in i02)==bool(int(r['historical']))and(q in w8)==bool(int(r['color']))and(q in w37)==bool(int(r['trace']))
        ids=vertices[k];pts=[screen[j]for j in ids];sample=add(q,(.5,.5))
        xyz=area(*pts)
        bary=[area(sample,pts[(m+1)%3],pts[(m+2)%3])/xyz for m in range(3)]
        assert abs(sum(bary)-1.)<1.e-10
        pts32=[s32[j]for j in ids]
        b32=[area(sample,pts32[(m+1)%3],pts32[(m+2)%3])/area(*pts32)for m in range(3)]
        assert min(b32)>0 and abs(sum(b32)-1.)<1.e-10
        if min(bary)<0:
            assert q==(244,709)
            alternate=[screen[j]for j in vertices[2*f+3-k]]
            assert all(area(sample,alternate[(m+1)%3],alternate[(m+2)%3])/area(*alternate)>0 for m in range(3))
        # This model uses the measured triangle's plane at the center, even
        # in the one sensitivity case where an f64-only classification switches.
        d32=distance(sample,*[s32[j]for j in edges[f][0]])
        weight=[x/locals0[j][1]for j,x in zip(ids,bary)];total=sum(weight)
        local=tuple(sum(b*locals0[j][0][m]for b,j in zip(weight,ids))/total for m in range(3))
        n=oriented(faces[f],local)
        inside,outside=edges[f]
        edge=distance(sample,*[screen[j]for j in inside])
        border=min(distance(sample,screen[u],screen[v0])for u,v0 in outside)
        pos[q]=(k,f,r['group'],local,n,edge,border)
        fixture.append((*q,*block(q),lane(q),f,k,r['group'],int(q in i02),int(q in w8),int(q in w37),abs(xyz)*.5,edge,border,*local,*n,min(bary),min(b32),d32,k if min(bary)>0 else 2*f+3-k))
    if save:
        put('fixture.csv','x y x0 y0 lane first_a first group i02 W8 W37 area_px2 diagonal_px boundary_px lx ly lz nx ny nz min_beta64 min_beta32 diagonal32_px first64',fixture)
        keep('fixture.sha256')
    return cells,corners0,pos,{'i02':i02,'W8':w8,'W37':w37}
if __name__=='__main__':
    assert Path.cwd()==HERE and sys.argv[1].isalnum()
    path=HERE/sys.argv[1];path.mkdir();os.chdir(path)
    cells,raw,pos,sp=load_geometry(True)
    print('frozen fixture',len(cells),len(raw),len(pos),Counter(z[2]for z in pos.values()),{k:len(v)for k,v in sp.items()})
