"""Read four frozen 16 m cells and two local alternatives at Nora frame 488.
No tile generation, depth buffer, image rendering or timing. Coordinates in metres.
Run with python3 -B. Only report local projections, never infer visible coverage.
"""
from pathlib import Path
from math import sin, cos, tan, radians, hypot, isfinite, floor, ceil
import struct, csv, json
A=Path(__file__).resolve().parent
D=A.parents[1]
F=D/'stock/frozen'
world=F/'fixtures/world'
def read(name,offset,kind):
    with name.open('rb') as f:
        f.seek(offset)
        return struct.unpack('<'+kind,f.read(struct.calcsize('<'+kind)))[0]
grade=F/'graphics/assets/atlas148/grade.f32'
def post(x,z):
    # Only the dry, finite, unedited nodes used below. No fallback to procedural terrain.
    assert not (1200<=x<2600 and -2200<=z<-300) and z<0 and x<4720 and x%16==z%16==0
    if z>=-5536:
        i=(x-64)//16+(z+5536)//16*292
        h=read(grade,8*i,'f')
        assert isfinite(h) and not isfinite(read(grade,8*i+4,'f'))
        assert x>=2048
        stage=read(world/'catchment.bin',2*((x-2048)//16+(z+11008)//16*1201),'H')/8
        assert stage==0 and h>5
        return h,'grade'
    assert 0<x<2048
    u,v=1536+x//16,1536+z//16
    for fp in ('studio06.bin','foothills.bin'):
        tile=read(world/fp,2*(v//32*96+u//32),'H')
        if tile:
            b=read(world/fp,2*(96*96+(tile-1)*1024+v%32*32+u%32),'H')
            if b!=65535:
                h=b/8-512
                assert h>5
                return h,fp
    raise ValueError((x,z))
def faces(x,z,s):
    nodes=[]; sources=[]
    for i,j in [(x,z),(x+s,z),(x,z+s),(x+s,z+s)]:
        h,src=post(i,j)
        nodes.append((i,h,j))
        sources.append(src)
    # Detailed map and the interior (non-cascade) coarse survey use this diagonal.
    return {'tile':(24+x//1024)+(24+z//1024)*48,'xyz':nodes,'source':sources}
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def unit(v):return tuple(x/hypot(*v) for x in v)
def cross(a,b):return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))
def basis(f):
    r=unit(cross(f,(0,1,0)))
    return r,cross(r,f)
def project(leg,p,yaw,pitch,x,z):
    a,b=radians(yaw),radians(pitch)
    f=(sin(a)*cos(b),-sin(b),-cos(a)*cos(b))
    eye=sub(p,[36*t for t in f])
    r,u=basis(f)
    scale=1003.5/tan(radians(21.5))
    cell=faces(x,z,16)
    pts=[]
    for point in cell['xyz']:
        ray=sub(point,eye)
        w=dot(f,ray)
        assert w>0.55
        px=1426.5+scale*dot(ray,r)/w
        py=1003.5-scale*dot(ray,u)/w
        assert 0<px<2853 and 0<py<2007
        pts.append((px,py))
    # Conservative bounds valid also between vertices (triangle inequality).
    d0=hypot(*sub(cell['xyz'][0],eye))
    diameter=max(hypot(*sub(q,cell['xyz'][0])) for q in cell['xyz'])
    assert 3290<d0-diameter and d0+diameter<5180
    top=eye[1]+5180*max(0,sin(radians(21.5-pitch)))
    assert top<1660 and eye[0]<3800
    aabb=[(min(component),max(component)) for component in zip(*pts)]
    # Check a few pixel centres strictly inside either projected triangle.
    centres=[]
    for idx in [(0,2,1),(1,2,3)]:
        tri=[pts[k] for k in idx]
        for i in range(floor(aabb[0][0]),ceil(aabb[0][1])):
            for j in range(floor(aabb[1][0]),ceil(aabb[1][1])):
                side=[(b[0]-a[0])*(j+.5-a[1])-(b[1]-a[1])*(i+.5-a[0]) for a,b in zip(tri,tri[1:]+tri[:1])]
                if min(side)>0.01 or max(side)<-0.01:
                    centres.append((i,j))
    return dict(id=leg,origin=p,eye=eye,yaw=yaw,pitch=pitch,band_y_upper=top,cell=cell,range_bound=[d0-diameter,d0+diameter],xy=pts,aabb=aabb,interior_centres=centres)
def nora(dx=0,dy=0):
    with (D/'jobs/FX12/roofB/frames.csv').open() as f:
        row=next(r for r in csv.DictReader(f) if r['frame']=='488')
    eye=[float(row['c'+k]) for k in 'xyz']
    p=[float(row[k]) for k in 'xyz']
    f=unit(sub(p,eye));r,u=basis(f)
    x,y=int(row['AB_x'])+dx,int(row['AB_y'])+dy
    scale=tan(radians(19.5))/540.5
    ray=unit([a+scale*((x+.5-768)*b+(540.5-y-.5)*c) for a,b,c in zip(f,r,u)])
    result=dict(eye=eye,origin=p,pixel=[x,y],dir=ray)
    for s in (16,32):
        cell=faces(4608,-2976,s)
        matches=[]
        for idx in [(0,2,1),(1,2,3)]:
            a,b,c=[cell['xyz'][k] for k in idx]
            n=cross(sub(b,a),sub(c,a))
            t=dot(n,sub(a,eye))/dot(n,ray)
            q=[v+t*d for v,d in zip(eye,ray)]
            tx,tz=(q[0]-4608)/s,(q[2]+2976)/s
            if 0<tx<1 and 0<tz<1 and ((tx+tz<1)==(idx[0]==0)):
                matches.append(dict(face=idx,xyz=q,dist=t,tx=tx,tz=tz))
        assert len(matches)==1 and matches[0]['dist']<2170
        result[str(s)]=dict(cell=cell,crossing=matches[0])
    return result
fixed=[project('27',(2910,580,-1630),-8,22,2240,-5008),
       project('20',(2930,195,-706),3,19,3008,-4320),
       project('21',(2670,263,-3196),-19,15,1696,-6800),
       project('28',(1850,690,1390-200*7.85-10*6.85**2),4,16,2240,-4512)]
# The post filter taps clamp to ±3 px per axis, allow ±4 with linear interpolation.
samples=[nora(i,j) for i in range(-4,5) for j in range(-4,5)]
bounds={}
for size in ('16','32'):
    pts=[s[size]['crossing'] for s in samples]
    bounds[size]={key:[min(p[key] for p in pts),max(p[key] for p in pts)] for key in ('tx','tz','dist')}
print(json.dumps(dict(fixed=fixed,nora488=nora(),nora9x9=bounds),indent=2))
