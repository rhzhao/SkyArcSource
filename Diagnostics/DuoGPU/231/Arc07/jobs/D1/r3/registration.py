"""Full-frame sparse geometry registration and counterexamples. No GPU hit attribution."""
from build import *
from typing import NamedTuple
from functools import lru_cache
import struct, math, itertools
class Triangle(NamedTuple):
    source:str
    tid:int
    s:int
    kind:str
    page:int
    draw:int
    first:int
    tag:int
    ijk:tuple
    xyz:tuple
    winding:str
    area:float
    clip:int
class Hit(NamedTuple):
    t:Triangle
    z:int
    edge:float
    sub:int
def asf(u):return struct.unpack('>f',struct.pack('>I',u))[0]
def asu(x):return struct.unpack('>I',struct.pack('>f',x))[0]
def unpack(r):
    v=struct.unpack('>9f',bytes.fromhex(r['xyz_f32_hex']))
    return v[:3],v[3:6],v[6:]
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
@lru_cache(None)
def plane(xyz):
    # f32 vertices are dyadic rationals. Normalize the integer homogeneous plane.
    den=max(t.as_integer_ratio()[1] for p in xyz for t in p)
    a,b,c=[tuple(int(t*den)for t in p)for p in xyz]
    n=cross(sub(b,a),sub(c,a));p=(*[u*den for u in n],-dot(n,a))
    g=math.gcd(*p)
    if not g:return None
    d=g if next(i for i in p if i)>0 else -g
    return tuple(v//d for v in p)
def distances(a,b):
    x,y=plane(a),plane(b)
    if x is None or y is None:return None
    n=x[:3];m=y[:3];u=math.hypot(*n);v=math.hypot(*m)
    angle=math.degrees(math.atan2(math.hypot(*cross(n,m)),abs(dot(n,m))))
    err=max(max(abs(dot(n,p)+x[3])/u for p in b),max(abs(dot(m,p)+y[3])/v for p in a))
    return x==y,angle,err,len(set(a)&set(b))
def address(h):
    if h is None:return ''
    t=h.t
    return f'{t.kind}/{t.page}/{t.draw}/{t.first}'
def tri_id(h):return '' if h is None else f'{h.t.source}-{h.t.tid}'
def z(h):return '' if h is None else asf(h.z)
def tag(h):return ''if h is None else h.t.tag
def first(a):return a[0]if a else None
def veneer(h):return h.t.kind=='facade'
def ground(h):return h.t.kind in ('base','far','fine')
def glass(h):return int(h is not None and veneer(h)and h.t.tag in (32,37,63))
def plane_repeats(hs):
    counts=Counter(plane(h.t.xyz)for h in hs)
    return sum(n*(n-1)//2 for p,n in counts.items()if p is not None)
def front_repeats(hs):
    if not hs:return 0
    p=plane(hs[0].t.xyz)
    return sum(plane(h.t.xyz)==p for h in hs[1:])if p else 0
def ties(hs):return sum(a.z==b.z for a,b in zip(hs,hs[1:]))
def gap(hs):return hs[0].z-hs[1].z if len(hs)>1 else ''
def mask(hits,q,h,center=True):
    if h is None:return ''
    s,x,y=q;answer=0
    for j in (0,1):
        for i in (0,1):
            at=s,(x&~1)+i,(y&~1)+j
            a=[u for u in hits.get(at,[])if veneer(u)]
            if any(u.t==h.t for u in (a[:1]if center else a)):answer|=1<<(j*2+i)
    return answer
def take():
    cover=[defaultdict(list),defaultdict(list)]
    for label in ('facade','terrain','other','grove'):
        a={}
        for t in load_z(label+'-tris.csv.z'):
            id_,s=nums(t,'id serial')
            a[id_]=Triangle(label,id_,s,t['kind'],*nums(t,'page draw0 first tag'),nums(t,'i0 i1 i2'),unpack(t),t['winding'],float(t['area']),int(t['clip_mask']))
        for row in load_z(label+'-cover.csv.z'):
            i,x,y,m,d,subtri=nums(row,'id x y mode depth_bits subtri')
            assert d==asu(float(row['depth']))
            v=a[i];h=Hit(v,d,float(row['edge']),subtri)
            cover[m][v.s,x,y].append(h)
    for a in cover:
        for v in a.values():v.sort(key=lambda t:(t.z,t.t.tid,t.sub),reverse=True)
    return cover
def active_tiles():
    groups=defaultdict(lambda:defaultdict(set))
    for r in read('tiles.csv'):
        s,series,rep,t=nums(r,'serial series rep tile')
        if r['visible']==r['in_detail']=='1':groups[s][series,rep].add(t)
    active={}
    for s,sets in groups.items():
        distinct=set(map(frozenset,sets.values()))
        if s in {r[0]for r in map(xy,read('points.csv'))}|set(FIX):assert len(distinct)==1,(s,len(distinct))
        active[s]=next(iter(distinct))
    stream=read('stream.csv')
    assert all(nums(r,'uploads charged')==nums(r,'prior_n prior_bytes')for r in stream)
    return active
def chosen(a,s,active):
    return [h for h in a if (h.t.kind!='base' or h.t.page not in active[s])and(h.t.kind!='fine'or h.t.page in active[s])and h.t.kind not in ('air_bind','fused_far')]
def rays():
    views={}
    for r in read('view_check.csv'):
        v=np.array(struct.unpack('>16f',bytes.fromhex(r['vp_f32_hex']))).reshape(4,4).T
        origin=np.array([np.float32(r[k])for k in ('px','py','pz')],dtype='f8')
        assert np.all(v[2,:3]==0)
        views[int(r['serial'])]=origin,np.linalg.inv(v),v[2,3]
    return views
def ray(v,q):
    o,inv,near=v[q[0]]
    d=inv@np.array([2.*(q[1]+.5)/W-1.,1.-2.*(q[2]+.5)/H,0.,1.])
    eye=o+inv[:3,2]*near
    assert abs(d[3])<1e-7
    return eye,d[:3],near
def ocean(v,q,h):
    eye,d,n=ray(v,q)
    if d[1]>=0:return ('','',0)
    lo=max(n,(3.5-eye[1])/d[1]);hi=min((-3.5-eye[1])/d[1],35915.5/max(abs(d[0]),abs(d[2])))
    if hi<lo:return ('','',0)
    return lo,hi,int(h is None or lo<=n/asf(h.z))
def context(sn):
    fmt=np.dtype([('pg','u1'),('bin','u1'),('tag','i1'),('draw','u1'),('first','<u4'),('z','<f4'),('runner','<f4'),('edge','<f4'),('snap_first','<u4'),('snap_pg','u1'),('snap_tag','i1'),('hits','<u2'),('snap_z','<f4')])
    path=K/f'data/context-{sn}.z';digest(path)
    return np.frombuffer(zlib.decompress(path.read_bytes()),fmt).reshape(H,W)
def crosscheck(cover,pixels):
    receipt=[]
    for s in (*FIX,524,558):
        v=context(s);n=events=0
        for q in pixels:
            if q[0]!=s:continue
            n+=1;y=q[2];x=q[1];p=v[y,x]
            a,b=([h for h in data.get(q,[])if veneer(h)]for data in cover)
            assert len(a)==p['hits'],q
            events+=len(a)
            for seq,prefix in ((a,''),(b,'snap_')):
                if not seq:assert p[prefix+'pg']==0
                else:
                    h=seq[0]
                    assert (h.t.page,h.t.first,h.t.tag,h.z)==tuple(int(p[prefix+k])for k in ('pg','first','tag'))+(asu(p[prefix+'z']),),q
            assert (a[1].z if len(a)>1 else 0)==asu(p['runner'])
            if a:assert a[0].t.draw+1==p['draw']
        receipt.append((s,n,events,0))
    table('prior_check.csv','serial pixels events mismatches',receipt)
    print('prior centers',sum(r[1]for r in receipt),'mismatches',0)
def register(cover,active,views,points):
    base,snap=cover
    rows=[];all_hits=[];pair_rows=[];radii=[];roll=[]
    for pos in points:
        q=xy(pos);s,x,y=q
        raw=base.get(q,[]); seq=chosen(raw,s,active)
        fa=[h for h in seq if veneer(h)];fs=[h for h in snap.get(q,[])if veneer(h)]
        h=first(fa);f=first(fs)
        detail=first([u for u in raw if u.t.kind=='fine'])
        coarse=first([u for u in raw if u.t.kind in ('base','far')])
        land=first([u for u in seq if ground(u)])
        fused=first([u for u in seq if u.t.kind.startswith('fused')])
        tree=first([u for u in seq if u.t.kind in ('wild','avenue')])
        air=first([u for u in seq if u.t.kind in ('air','outfit','canopy')])
        k=first(seq);assert k
        very_close=0;cp=0
        opaque=[u for u in seq if veneer(u)or ground(u)or u.t.kind.startswith('fused')]
        for i,j in itertools.combinations(range(len(opaque)),2):
            a,b=opaque[i],opaque[j]
            val=distances(a.t.xyz,b.t.xyz)
            if not val:continue
            exact,angle,err,shared=val
            near=angle<=.01 and err<=.001
            cp+=int(exact);very_close+=int(near)
            if i==0 or near or a.z-b.z<=8 or shared:
                pair_rows.append((*q,tri_id(a),tri_id(b),i,j,address(a),address(b),int(exact),int(near),angle,err,shared,a.z-b.z,a.t.winding,b.t.winding))
        eye,dir_,near=ray(views,q)
        for rank,u in enumerate(raw):
            t=u.t;dist=near/z(u)
            all_hits.append((*q,rank,int(u in seq),tri_id(u),address(u),t.tag,t.winding,t.area,t.clip,u.edge,u.z,z(u),dist,*(eye+dir_*dist),*t.ijk))
        combined=first(opaque)
        assert combined==k
        slab=ocean(views,q,k)
        rows.append((*q,pos['class'],address(k),tri_id(k),z(k),k.t.area,k.t.tag,k.t.winding,k.edge,k.t.clip,
            len(fa),address(h),glass(h),sum(map(glass,fa)),gap(fa),ties(fa),plane_repeats(fa),front_repeats(fa),
            sum(a.t.area<.25 for a in fa),sum(a.t.area<1 for a in fa),sum(a.t.area<4 for a in fa),int(address(h)!=address(f)),
            mask(base,q,h),mask(base,q,h,False),address(f),address(land),z(land),k.z-land.z if land else '',address(coarse),z(coarse),
            address(detail),z(detail),address(fused),z(fused),address(tree),z(tree),address(air),*slab,
            len(opaque),cp,very_close,ties(opaque),gap(opaque)))
        for r in (0,1,2,3,4):
            pixels=[(s,i,j)for i in range(max(0,x-r),min(W,x+r+1))for j in range(max(0,y-r),min(H,y+r+1))]
            tally=Counter()
            for p in pixels:
                a=chosen(base.get(p,[]),s,active)
                b=[u for u in a if veneer(u)]
                front=first(b)
                tally['facade']+=bool(b)
                tally['glass']+=glass(front)
                tally['allglass']+=int(any(map(glass,b)))
                tally['micro']+=int(bool(front and front.t.area<1))
                tally['same']+=int(bool(front and h and h.t==front.t))
                tally['tree']+=int(any(u.t.kind in ('wild','avenue')for u in a))
                tally['air']+=int(any(u.t.kind in ('air','outfit','canopy')for u in a))
                tally['terrain']+=int(bool(a and ground(a[0])))
            radii.append((*q,r,len(pixels),*[tally[k]for k in 'facade glass allglass micro same tree air terrain'.split()]))
        for frame in FIX:
            p=frame,x,y
            m=chosen(base.get(p,[]),frame,active)
            fv=[u for u in m if veneer(u)]
            c=first(fv)
            roll.append((*q,pos['class'],frame,int(p==q),int(in_window(*p)),address(first(m)),address(c),tag(c),len(fv),glass(c),c.t.area if c else '',ties(fv),plane_repeats(fv)))
    table('candidates.csv','serial x y class front address_id front_z front_px2 front_tag winding edge_px clip_mask facade_n facade_front f_glass any_glass_layers f_gap_ulp f_ties f_exact_plane_pairs f_front_exact_planes f_lt025 f_lt1 f_lt4 snap_changes_f quad_front_mask quad_coverage_mask snapped_facet terrain terrain_z front_minus_land_ulp coarse coarse_z fine fine_z fused fused_z tree tree_z static_air sea_min_m sea_max_m sea_can_precede opaque_candidates exact_plane_pairs near_plane_pairs equal_depth_neighbors front_gap_ulp',rows)
    table('layers.csv','serial x y rank_including_alternatives in_model id geometry tag winding px2 clip_mask edge_px z_bits z axial_m approx_x approx_y approx_z i0 i1 i2',all_hits)
    table('pairs.csv','serial x y first_id second_id i j a b exact_plane near_plane normal_degrees max_residual_m shared_xyz depth_gap_ulp a_order b_order',pair_rows)
    table('neighborhood.csv','serial x y radius count facades front_glass any_glass front_facade_lt1 same_front_face tree static_air terrain_first',radii)
    table('controls.csv','serial x y class control_sn same_frame roi325 model_first facade_front tag f_n f_glass f_px2 ties exact_plane_pairs',roll)
    print('registered',len(rows),'all layer rows',len(all_hits),'fixed controls',len(roll))
def core():
    guard()
    points=read('points.csv');pixels=list(map(xy,read('pixels.csv')))
    cover=take();active=active_tiles();views=rays()
    crosscheck(cover,pixels)
    register(cover,active,views,points)
    return cover,active,views
if __name__=='__main__':core();store('registration.sha256')
