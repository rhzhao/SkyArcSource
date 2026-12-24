"""Independent clipping checks and geometric cross-sections. No trajectory output."""
from decode import decode, read, root, packets
from roofs import validate, box, point, roof, sweep, track, DIR, top, X, Z, C, np, cells, record
from grid import tri_max
import math, json, csv
def clip(poly,a,b,limit):
    if not poly:return []
    out=[]
    v=poly[-1]
    dv=a*v[0]+b*v[2]-limit
    if abs(dv)<1e-10:dv=0.
    for p in poly:
        dp=a*p[0]+b*p[2]-limit
        if abs(dp)<1e-10:dp=0.
        if (dp>0)!=(dv>0):
            t=dv/(dv-dp)
            out.append([x+t*(y-x) for x,y in zip(v,p)])
        if dp<=0:out.append(p)
        v,dv=p,dp
    return out
def clipped(face,planes):
    highest=None
    for ids in ([0,1,2],[0,2,3]) if len(face)==4 else ([0,1,2],):
        poly=[face[i].tolist() for i in ids]
        for plane in planes:
            poly=clip(poly,*plane)
            if not poly:break
        if poly:
            p=max(poly,key=lambda v:v[1])
            if highest is None or p[1]>highest[1]:
                highest=p
    return highest
def rectangular(x0,z0,x1,z1):
    return [(1,0,x1),(-1,0,-x0),(0,1,z1),(0,-1,-z0)]
def section(x1,x2,r):
    # Airframe-centred transect defined by supplied old-town and lake landmarks.
    k=-225/916
    z=lambda x:-2975+(x-1484)*k
    bounds=[x1-r,z(x2)-r,x2+r,z(x1)+r]
    # Minkowski sum of two endpoint squares and their connecting strip.
    b=z(0)
    w=r*(1+abs(k))
    return bounds,rectangular(*bounds)+[(-k,1,b+w),(k,-1,-b+w)]
def direct(requests):
    exact={}
    for layer in range(9):
        p,s=decode(layer)
        lo,hi=p.min(1),p.max(1)
        for key,(bounds,planes) in requests.items():
            x0,z0,x1,z1=bounds
            def previous():
                return exact[key]['y'] if key in exact else -np.inf
            ids=np.flatnonzero((hi[:,1]>previous())&(hi[:,0]>=x0)&(lo[:,0]<=x1)&(hi[:,2]>=z0)&(lo[:,2]<=z1))
            for index in ids[np.argsort(hi[ids,1])[::-1]]:
                if hi[index,1]<=previous():break
                v=clipped(p[index],planes)
                if v is not None and v[1]>previous():
                    exact[key]=dict(x=v[0],y=v[1],z=v[2],layer=layer,face=int(index))
        del p,s,lo,hi
    return exact
def main():
    validate()
    for name in ['graphics/src/world.rs','graphics/src/apple/scene.rs','graphics/src/world/kovik.rs','graphics/src/apple/route.rs','graphics/external_aircraft.rs']:
        read(name)
    # Challenge max-in-square using vertical, degenerate and corner-touching faces.
    rng=np.random.default_rng(217)
    q=rng.integers(-16,17,size=(5000,3,3)).astype(float)
    q[:100,1]=q[:100,0]
    q[100:200,:,0]=4.
    q[200:300,:,2]=0.
    q[300]=[[-2,10,-2],[14,10,-2],[-2,10,14]]
    check=tri_max(q,0,0,4,4)
    for t,h in zip(q,check):
        ref=clipped(t,rectangular(0,0,4,4))
        assert (ref is None and h==-np.inf) or (ref and abs(ref[1]-h)<1.e-7),(t,h,ref)
    assert check[300]==10
    print('5000 triangle-box comparison cases passed')
    rows=list(csv.DictReader((DIR/'east.csv').open()))
    assert len(rows)==24
    for row in rows:
        h=point(float(row['peak_x']),float(row['peak_z']))
        assert h['tower']==row['id'] and abs(h['top_y']-float(row['top_y']))<1e-5,(row,h)
    print('24 east tower peaks recovered from 4 m cells')
    i,j,i1,j1=cells(2850,-3660,3250,-2850)
    dz,dx=np.where(top[j:j1,i:i1]>=80)
    found=[record(i+int(u),j+int(v))['tower'] for u,v in zip(dx,dz)]
    assert set(found)=={row['id'] for row in rows}
    print('cells >=80 in east survey',len(found),'all assigned, towers',len(set(found)))
    areas={'east':(2950,-3660,3220,-2890),'north':(1700,-3980,2460,-3520),
           'old':(1472,-2987,1496,-2963),'lake':(2388,-3212,2412,-3188),
           'east_gap':(2900,-3404,3320,-3352),'inner':(2900,-3393,3320,-3363),
           'north_4m':(2900,-3408,3320,-3352),'south_4m':(2900,-3404,3320,-3348),
           'extend_east':(2900,-3404,3500,-3352)}
    requests={k:(v,rectangular(*v)) for k,v in areas.items()}
    for r in (0,1,12,15):requests['old_lake_line_'+str(r)]=section(2900,3320,r)
    raw=direct(requests)
    data={}
    for name,(bounds,planes) in requests.items():
        if name in areas:
            h=box(*bounds)
        else:
            r=int(name.rsplit('_',1)[-1])
            z=lambda x:-2975-(x-1484)*225/916
            h=sweep((2900,0,z(2900)),(3320,0,z(3320)),r)
            if h:h={k:v for k,v in h.items() if k in ('top_y','packet','face','cell_x','cell_z','tower')}
        truth=raw.get(name)
        if truth:assert h['top_y']+1e-6>=truth['y'],(name,h,truth)
        data[name]=dict(xz_box=bounds,planes=planes,exact=truth,grid=h)
        print(name,'grid',h['top_y'] if h else None,'direct',truth)
    (DIR/'comparison.json').write_text(json.dumps(data,indent=2)+'\n')
    # Local synthetic stress cases, not proposed flight paths.
    peak=(3122.,190.,-3300.)
    for dst in [peak,(3122.,193.,-3300.),(3132.,190.,-3300.),(3122.,190.,-3290.)]:
        assert abs(sweep(peak,dst)['clearance']-.48)<1e-4
    off=(3122.,200.,-3378.)
    low=(3122.,150.,-3300.)
    for a,c,key in [(off,low,'camera'),(low,off,'plane')]:
        r=track([(0,a,c),(1,a,c)])
        assert r[key]['nonpositive_segments']==1
        assert sum(r[k]['nonpositive_segments'] for k in ('plane','camera'))==1
    # Both endpoints are clear; an intermediate grid column is not.
    a,b=(3070.,165.,-3300.),(3160.,165.,-3300.)
    assert all(sweep(v,v,1.)['clearance']>0 for v in (a,b))
    hit=sweep(a,b,1.)
    assert hit['clearance']<0 and hit['tower']=='E085'
    print('hover/vertical/axis sweeps passed; camera-only and aircraft-only conflicts separated; endpoint-only miss',hit)
    print('static area-only checks, no authored flight samples examined')
if __name__=='__main__':main()
