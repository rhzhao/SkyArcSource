"""Standalone standard-library CPU test, needs only cases.json. No writes."""
import json, math, struct, sys
from pathlib import Path
if not __debug__: raise SystemExit('assertions required')
def f(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return format(struct.unpack('<I',struct.pack('<f',x))[0],'08x')
def total(v):return f(f(v[0]+v[1])+v[2])
def sub(x,y):return [f(a-b)for a,b in zip(x,y)]
def project(x,mat):
    return [f(total([f(x[j]*mat[j][k])for j in range(3)])+mat[3][k]) for k in range(4)]
def viewport(v):
    x,y,_,w=v
    return (round((1+x/w)*768*256),round((1-y/w)*540.5*256))
def det(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def bc(v,t,p,strict=True):
    a,b,c=[v[i]for i in t]
    d=det(a,b,c);assert d
    q=[]
    for x,y in [(b,c),(c,a),(a,b)]:
        z=det(x,y,p);dx,dy=sub(y,x)
        if d<0:dx=-dx;dy=-dy
        if strict and (z*d<0 or (z==0 and not (dy<0 or (dy==0 and dx>0)))):return None
        q.append(f(z/d))
    return q
def run(env,r):
    w=r['world']
    w=w+[[f(f(x+y)*.5) for x,y in zip(w[0],w[2])]]
    rel=[sub(x,env['origin'])for x in w]
    clip=[project(x,env['vp_columns'])for x in rel];assert clip==r['check_clip']
    loc=[sub(x,env['eye'])for x in rel]
    v=list(map(viewport,clip))
    p=tuple(round(x*256)for x in r['point'])
    i=r['first']
    old=[(i,(0,1,2)),(i+3,(0,2,3))]
    left=[(i,(0,1,4)),(i,(4,1,2))]
    one=left+[old[1]]
    both=left+[(i+3,(0,4,3)),(i+3,(4,2,3))]
    def hits(draws):return [(k,t)for k,t in draws if bc(v,t,p)is not None]
    def ids(draws):return [k for k,t in hits(draws)]
    assert hits(old)==hits(old[:1])+hits(old[1:])
    exp=r['expect']
    if r['name']in ('gap','overlap'):
        assert ids(old)==exp['before'] and ids(one)==exp['after']
        assert len(ids(both))==1
        print(r['name'],r['point'],ids(old),ids(one),ids(both))
        return
    def interp(t,at,field):
        b=bc(v,t,at,False)
        q=[f(x/clip[j][3])for j,x in zip(t,b)]
        return f(total([f(ww*field[j])for j,ww in zip(t,q)])/total(q))
    def shade(tris):
        ts=[t for k,t in hits(tris)if k==exp['parent']]
        assert len(ts)==1
        t=ts[0];raw=interp(t,p,[r['tag']]*5)
        def position(pt):return [interp(t,pt,r)for r in zip(*loc)]
        l=position(p)
        dx=sub(position((p[0]^256,p[1])),l)
        dy=sub(position((p[0],p[1]^256)),l)
        g=[f(abs(x)+abs(y))for x,y in zip(dx,dy)]
        fp=max(f(.01),f(math.sqrt(total([f(x*x)for x in g]))))
        world_y=f(l[1]+f(env['eye'][1]+env['origin'][1]))
        return bits(raw),fp,world_y
    a,b=shade(old),shade(both)
    assert [a[0],b[0]]==exp['raw']
    assert all(abs(q[1]-x)<1e-7 for q,x in zip((a,b),exp['fp']))
    if r['name']=='aa_curb0':
        u=f(a[2]*f(.193));d=abs(f(f(u-math.floor(u))-.5))
        def curb(x):
            r=max(f(.012),f(f(x*f(.193))*.5));h=f(.036);lo=f(h-r)
            t=min(1.,max(0.,f(f(d-lo)/f(f(h+r)-lo))))
            return f(f(1-f(f(t*t)*f(3-f(2*t))))*min(1.,f(h/r)))
        delta=abs(curb(a[1])-curb(b[1]))
        assert abs(delta-exp['curb_delta'])<1e-7 and delta>.009
        print(r['name'],r['point'],a[1],b[1],delta)
    else:
        assert a[0]!=b[0]
        print(r['name'],r['point'],a[0],b[0])
if __name__=='__main__':
    info=json.loads(Path(sys.argv[1]).read_text())
    assert len(info['cases'])==6 and info['frame']==325
    for r in info['cases']:run(info,r)
    print('PASS six real quads, CPU only')
