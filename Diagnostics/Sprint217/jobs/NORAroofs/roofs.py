#!/usr/bin/env python3
"""Read-only static roof and clearance queries. World metres, +X east, -Z north."""
import argparse, csv, hashlib, json, math, sys
from pathlib import Path
import numpy as np
DIR=Path(__file__).resolve().parent
meta=json.loads((DIR/'grid.json').read_text())
def verify(name,sha):
    if hashlib.sha256(name.read_bytes()).hexdigest()!=sha:
        raise ValueError(f'stale input or grid {name}, rebuild under owner control')
def validate():
    for f,sha in meta['scripts'].items():
        verify(DIR/f,sha)
    for f,sha in meta['packet_hash'].items():
        verify(DIR.parents[1]/'frozen'/f,sha)
    for f,v in meta['aircraft'].items():
        verify(DIR.parents[1]/'frozen'/f,v['sha256'])
verify(DIR/'tops.npz',meta['sha256'])
with np.load(DIR/'tops.npz',allow_pickle=False) as d:
    top=d['height']
    source=d['source']
    X,Z,W,H,C=map(int,d['grid'])
packets=list(meta['packet_hash'])
with (DIR/'east.csv').open() as f:
    towers=[(int(r['first_face']),int(r['last_face']),r['id']) for r in csv.DictReader(f)]
def record(i,j):
    code=int(source[j,i])
    if code<0:return None
    layer,k=divmod(code,4000000)
    b=dict(top_y=float(top[j,i]),cell_x=X+i*C,cell_z=Z+j*C,packet=packets[layer],face=k)
    if layer==4 and top[j,i]>=80:
        for lo,hi,tower in towers:
            if lo<=k<=hi:
                b['tower']=tower
                break
    return b
def cells(x0,z0,x1,z1):
    if not all(math.isfinite(v) for v in (x0,z0,x1,z1)) or x0>x1 or z0>z1:
        raise ValueError('invalid box dimensions')
    if x0< -24576 or x1>=24576 or z0< -24576 or z1>=0:
        raise ValueError('outside surveyed static-packet domain, require |x|<24576 and -24576<=z<0')
    i0=max(0,math.ceil((x0-X)/C)-1)
    j0=max(0,math.ceil((z0-Z)/C)-1)
    i1=min(W,math.floor((x1-X)/C)+1)
    j1=min(H,math.floor((z1-Z)/C)+1)
    if i0>=i1 or j0>=j1:return None
    return i0,j0,i1,j1
def box(xmin,zmin,xmax,zmax):
    area=cells(xmin,zmin,xmax,zmax)
    if not area:return None
    i,j,i1,j1=area
    heights=top[j:j1,i:i1]
    dz,dx=np.unravel_index(heights.argmax(),heights.shape)
    return record(i+int(dx),j+int(dz))
def point(x,z,r=0.):
    """Highest physical face in any closed 4 m cell touched by the query square."""
    return box(x-r,z-r,x+r,z+r)
def roof(x,z,r=0.):
    hit=point(x,z,r)
    return None if hit is None else hit['top_y']
def sweep(a,b,r=12.,t0=0.,t1=1.):
    """Sweep an axis-aligned cube around a linear path; over-approximates all rotations."""
    if not all(math.isfinite(v) for v in (*a,*b,t0,t1,r)) or r<0 or t1<t0:
        raise ValueError('expected finite segment with nonnegative radius and duration')
    x,y,z=a
    u,v,w=b
    area=cells(min(x,u)-r,min(z,w)-r,max(x,u)+r,max(z,w)+r)
    if area is None:return None
    i,j,i1,j1=area
    xi=X+C*np.arange(i,i1)
    zj=Z+C*np.arange(j,j1)
    def interval(coord,p,q):
        if p==q:return np.zeros_like(coord,dtype=float),np.ones_like(coord,dtype=float)
        t=(coord-r-p)/(q-p)
        s=(coord+C+r-p)/(q-p)
        return np.minimum(t,s),np.maximum(t,s)
    ax,bx=interval(xi[None,:],x,u)
    az,bz=interval(zj[:,None],z,w)
    left=np.maximum(0.,np.maximum(ax,az))
    right=np.minimum(1.,np.minimum(bx,bz))
    high=top[j:j1,i:i1]
    inside=(left<=right+1.e-12)&np.isfinite(high)
    if not inside.any():return None
    fraction=np.clip(left if v>=y else right,0.,1.)
    gap=np.where(inside,y+(v-y)*fraction-r-high,np.inf)
    worst=np.unravel_index(gap.argmin(),gap.shape)
    f=float(fraction[worst])
    out=record(i+int(worst[1]),j+int(worst[0]))
    out.update(clearance=float(gap[worst]),t=t0+(t1-t0)*f,
               center=[x+f*(u-x),y+f*(v-y),z+f*(w-z)],radius=r,
               highest_top=float(np.max(high[inside])))
    return out
def frame(row,relative=False):
    t,x,y,z,cx,cy,cz=(float(row[k]) for k in ['t','x','y','z','cx','cy','cz'])
    return t,(x,y,z),((x+cx,y+cy,z+cz) if relative else (cx,cy,cz))
def track(frames,margin=0.,camera=1.,plane=12.,detail=False):
    if not all(math.isfinite(v) and v>=0 for v in (margin,camera,plane)) or plane<12 or camera<1:
        raise ValueError('minimum plane/camera half-widths are 12 m and 1 m; margin >= 0')
    radii={'plane':plane+margin,'camera':camera+margin}
    result={k:dict(radius=v,minimum=None,highest_top=None,nonpositive_segments=0) for k,v in radii.items()}
    prev=None
    count=0
    max_dt=0.
    for item in frames:
        if prev is None:
            prev=item
            continue
        dt=item[0]-prev[0]
        if not math.isfinite(dt) or dt<=0:
            raise ValueError('t must increase strictly; split disconnected legs into separate files')
        max_dt=max(max_dt,dt)
        count+=1
        line={'segment':count,'t0':prev[0],'t1':item[0]}
        for idx,(name,r) in enumerate(radii.items(),1):
            h=sweep(prev[idx],item[idx],r,prev[0],item[0])
            line[name]=h
            if h is None:continue
            dst=result[name]
            if dst['minimum'] is None or h['clearance']<dst['minimum']['clearance']:
                dst['minimum']=dict(h,segment=count)
            if dst['highest_top'] is None or h['highest_top']>dst['highest_top']:
                dst['highest_top']=h['highest_top']
            if h['clearance']<=0.001:dst['nonpositive_segments']+=1
        if detail:print(json.dumps(line,allow_nan=False))
        prev=item
    if not count:raise ValueError('at least two samples required')
    return dict(segments=count,max_dt=max_dt,**result)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for action,names in [('point','x z'),('box','xmin zmin xmax zmax'),('line','x y z x1 y1 z1')]:
        sp=sub.add_parser(action)
        for name in names.split():sp.add_argument(name,type=float)
        if action!='box':sp.add_argument('radius',type=float,nargs='?',default=0. if action=='point' else 12.)
    sp=sub.add_parser('track',help='CSV t,x,y,z,cx,cy,cz, world metres')
    sp.add_argument('csv')
    sp.add_argument('--relative-eye',action='store_true',help='camera vector relative to aircraft')
    sp.add_argument('--plane',type=float,default=12.)
    sp.add_argument('--camera',type=float,default=1.)
    sp.add_argument('--margin',type=float,default=0.)
    sp.add_argument('--detail',action='store_true')
    args=p.parse_args()
    validate()
    if args.command=='point':r=point(args.x,args.z,args.radius)
    if args.command=='box':r=box(args.xmin,args.zmin,args.xmax,args.zmax)
    if args.command=='line':r=sweep((args.x,args.y,args.z),(args.x1,args.y1,args.z1),args.radius)
    if args.command=='track':
        fd=sys.stdin if args.csv=='-' else open(args.csv,encoding='utf-8-sig',newline='')
        with fd:
            r=track((frame(row,args.relative_eye) for row in csv.DictReader(fd)),args.margin,args.camera,args.plane,args.detail)
    print(json.dumps(r,ensure_ascii=False,allow_nan=False))
    if args.command=='track' and any(r[k]['nonpositive_segments'] for k in ('plane','camera')):return 2
    if args.command=='line' and r and r['clearance']<=.001:return 2
    return 0
if __name__=='__main__':
    try:sys.exit(main())
    except (KeyError,ValueError,OSError) as e:sys.exit(f'bad input: {e}')
