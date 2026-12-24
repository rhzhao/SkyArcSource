"""Read-only: independently clip static faces to one suspect swept segment."""
import argparse, csv, json, math, sys
from audit import direct, rectangular
from roofs import validate, frame, sweep
def footprint(a,b,r):
    x,_,z=a
    u,_,w=b
    bounds=[min(x,u)-r,min(z,w)-r,max(x,u)+r,max(z,w)+r]
    planes=rectangular(*bounds)
    length=math.hypot(x-u,z-w)
    if length:
        nx,nz=(z-w)/length,(u-x)/length
        center=nx*x+nz*z
        half=r*(abs(nx)+abs(nz))
        planes.extend([(nx,nz,center+half),(-nx,-nz,half-center)])
    return bounds,planes
def refine(previous,current,plane=12.,camera=1.,margin=0.):
    if not all(math.isfinite(v) and v>=0 for v in (margin,camera,plane)) or plane<12 or camera<1:
        raise ValueError('minimum plane/camera half-widths are 12 m and 1 m; margin >= 0')
    if previous[0]>=current[0]:raise ValueError('timestamps must increase')
    queries={}
    results={}
    for name,idx,r in [('plane',1,plane+margin),('camera',2,camera+margin)]:
        a,b=previous[idx],current[idx]
        g=sweep(a,b,r,previous[0],current[0])
        queries[name]=footprint(a,b,r)
        results[name]=dict(grid=g,lowest_bottom=min(a[1],b[1])-r)
    values=direct(queries)
    for name,d in results.items():
        d['clipped_top']=values.get(name)
        d['lower_bound']=None
        if d['clipped_top']:
            h=d['clipped_top']['y']
            if d['grid'] is None or d['grid']['highest_top']<h-1e-5:
                raise RuntimeError('grid and direct check disagree; inspect before use')
            d['lower_bound']=max(d['grid']['clearance'],d['lowest_bottom']-h)
    return results
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv')
    p.add_argument('segment',type=int,help='1-based segment number, same as roofs.py track')
    p.add_argument('--relative-eye',action='store_true')
    p.add_argument('--plane',type=float,default=12.)
    p.add_argument('--camera',type=float,default=1.)
    p.add_argument('--margin',type=float,default=0.)
    args=p.parse_args()
    validate()
    if args.segment<1:raise ValueError('segment must be >=1')
    with open(args.csv,encoding='utf-8-sig',newline='') as fd:
        for i,row in enumerate(csv.DictReader(fd)):
            if i==args.segment-1:previous=frame(row,args.relative_eye)
            if i==args.segment:
                result=refine(previous,frame(row,args.relative_eye),args.plane,args.camera,args.margin)
                print(json.dumps(result,allow_nan=False))
                return 2 if any(v['lower_bound'] is not None and v['lower_bound']<=.001 for v in result.values()) else 0
    raise ValueError('requested segment absent')
if __name__=='__main__':
    try:sys.exit(main())
    except (KeyError,ValueError,OSError) as e:sys.exit(f'bad input: {e}')
