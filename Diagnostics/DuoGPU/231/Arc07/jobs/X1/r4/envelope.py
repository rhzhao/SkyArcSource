"""Post-hoc bounds for independent screen-coordinate rounding errors.
Only the frozen CPU clip words are used. This is not a statement about a GPU.
"""
from fractions import Fraction as Q
from verify_local import unpack, rows, u32, det
from inputs import R, put, publish
import json
RADII=(512,256,128)
def project(q):
    x,y,z,w=map(Q,q)
    assert w>z>0
    return (Q(768)*(w+x)/w,Q(1081,2)*(w-y)/w,z/w)
def cut_side(clip):
    # Retain the original unrounded z/w plane. All clip points are strictly
    # before the far plane and beyond the near plane in this cohort.
    pts=list(map(project,clip))
    if not all(0<=x<=1536 and 0<=y<=1081 for x,y,z in pts):
        for axis,side,bound in ((0,1,0),(0,-1,1536),(1,1,0),(1,-1,1081)):
            if not pts:break
            a=pts[-1];da=side*(a[axis]-bound)
            out=[]
            for b in pts:
                db=side*(b[axis]-bound)
                if da*db<0:out.append(tuple((da*y-db*x)/(da-db) for x,y in zip(a,b)))
                if db>=0:out.append(b)
                a=b;da=db
            pts=out
    return [(pts[0],pts[j-1],pts[j]) for j in range(2,len(pts))]

def interval(v,p):
    # Exact separation in the L-infinity metric. If a candidate is pushed
    # onto p, its unperturbed barycentric counterpart must lie in the box.
    a,b,c=v
    area=det(a,b,c)
    xy_gap=max(max(min(r[k] for r in v)-p[k],p[k]-max(r[k] for r in v)) for k in (0,1))
    zlo=min(t[2] for t in v)
    zhi=max(t[2] for t in v)
    if not area:return xy_gap,None,lambda h:(zlo,zhi)
    n=1 if area>0 else -1
    edges=[(b,c),(c,a),(a,b)]
    margins=[n*det(u,w,p)/(abs(w[0]-u[0])+abs(w[1]-u[1])) for u,w in edges]
    out=max(xy_gap,-min(margins))
    z=sum(det(u,w,p)*t[2] for (u,w),t in zip(edges,v))/area
    slopex=sum((u[1]-w[1])*t[2] for (u,w),t in zip(edges,v))/area
    slopey=sum((w[0]-u[0])*t[2] for (u,w),t in zip(edges,v))/area
    speed=abs(slopex)+abs(slopey)
    def limits(h):
        return (max(zlo,z-h*speed),min(zhi,z+h*speed))
    return out,min(margins),limits

def run(prefix,name):
    records=unpack(prefix,name)
    points=rows(prefix+'-pixels.csv')
    results=[]
    for sn,src in records.items():
        batch=[]
        for key,tag,clip,was_clipped in src:
            for shape in cut_side(clip):
                xmin,ymin=(min(t[i] for t in shape) for i in range(2))
                xmax,ymax=(max(t[i] for t in shape) for i in range(2))
                # Float comparison is only a coarse rejection with >0.24 px
                # slack relative to the strongest tested radius.
                batch.append((float(xmin)-.25,float(xmax)+.25,float(ymin)-.25,float(ymax)+.25,key,tag,shape))
        for r in [k for k in points if int(k['serial'])==sn]:
            x=int(r['x']);y=int(r['y'])
            p=Q(2*x+1,2),Q(2*y+1,2)
            pool=[];front=[]
            for x0,x1,y0,y1,key,tag,shape in batch:
                if not (x0<=x+.5<=x1 and y0<=y+.5<=y1):continue
                gap,margin,bounds=interval(shape,p)
                if key==r['front'] and margin is not None and margin>0:front.append((margin,bounds))
                elif key!=r['front']:pool.append((key,tag,gap,bounds))
            (margin,bounds),=front
            assert u32(float(bounds(Q(0))[0]))==int(r['D32'],16)
            for div in RADII:
                h=Q(1,div)
                lower=u32(float(bounds(h)[0]))-1
                competitors=[]
                for key,tag,gap,other in pool:
                    if gap>h:continue
                    lo,hi=other(h)
                    assert lo<=hi
                    competitors.append((u32(float(hi))+1,key,tag))
                assert competitors
                upper,rival,tag=max(competitors)
                # One representable positive FP32 step outward on both sides.
                results.append(dict(serial=sn,x=x,y=y,changed=r['changed'],denominator=div,
                    front=r['front'],tag=r['tag'],margin_xy_px=float(margin),margin_fraction=str(margin),
                    coverage_bound=int(margin>h),rival_upper_key=rival,rival_tag=tag,front_lower_D32=f'{lower:08x}',
                    rival_upper_D32=f'{upper:08x}',word_gap_after_padding=lower-upper,
                    strictly_separated=int(lower>upper),guaranteed_in_model=int(margin>h and lower>upper)))
    publish(prefix+'-bounds.csv',results)
    summary=[]
    for d in RADII:
        for changed in (1,0):
            sub=[r for r in results if r['denominator']==d and int(r['changed'])==changed]
            bad=[r for r in sub if not r['guaranteed_in_model']]
            passing=[r for r in sub if r['guaranteed_in_model']]
            summary.append(dict(denominator=d,changed=changed,pixels=len(sub),proven_in_model=len(passing),
                         minimal_margin_px=min(r['margin_xy_px'] for r in sub),
                         min_padded_gap_of_passing=min(r['word_gap_after_padding'] for r in passing),
                         unresolved=[[r['serial'],r['x'],r['y']] for r in bad]))
    return summary
if __name__=='__main__':
    result=dict(x550=run('x550','cohort'),i02=run('same','same-cohort'))
    put('bounds.json',json.dumps(result,indent=2,sort_keys=True)+'\n')
    for k,v in result.items():
        for r in v:print(k,r)
