"""Scalar checks of N's recorded normals and footprint, plus visible-neighbor controls."""
from compare6 import *
def angle(a,b):
    if norm(a)==0 or norm(b)==0:return None
    return math.degrees(math.atan2(norm(cross(a,b)),dot(a,b)))
def normal32(dx,dy,p):
    # Explicitly separate products and adds as an alternative diagnostic model.
    c=tuple(vf(vf(dy[j]*dx[k])-vf(dy[k]*dx[j]))for j,k in ((1,2),(2,0),(0,1)))
    z=max(vf(1.e-18),dot32(c,c))
    n=tuple(vf(y*vf(1./math.sqrt(z)))for y in c)
    return scale(n,-1.)if dot32(n,p)>0 else n
def foot32(dx,dy):
    z=tuple(vf(abs(a)+abs(b))for a,b in zip(dx,dy))
    return max(vf(.01),vf(math.sqrt(dot32(z,z))))
def maxabs(a,b):return max(abs(v)for v in sub(a,b))
def stats(values):
    if not values:return ('','','','')
    values=sorted(values)
    return (values[0],values[math.ceil(len(values)*.5)-1],values[math.ceil(len(values)*.95)-1],values[-1])
def solve():
    guard();obs=input_table()
    cells,_,pos,sets=load_geometry()
    rows0=[];edges=[];bins=defaultdict(list);sums=defaultdict(list);counts=Counter()
    for run in ARMS:
        for t in FOUR:
            for q in sortedq(pos):
                r=obs[run,t,q];v=words(r)
                if not v[0]or not(v[0]>>31):continue
                values=tuple(map(uf,v[1:]))
                p=values[:3];dx=values[3:6];dy=values[6:9];n=values[9:12];fp=values[12];mat=values[13]
                assert all(math.isfinite(x)for x in values)
                k,f,group,local,ngeo,edge,border=pos[q]
                # The geometry and own-capture numerical paths do not share a normal.
                approx=normal(dx,dy,p);alt=normal32(dx,dy,p)
                est=footprint(dx,dy);est2=foot32(dx,dy)
                rawn=cross(dy,dx);facing=dot(n,scale(p,-1.))
                theta=angle(approx,n)
                metrics={'local_vs_model':maxabs(local,p),'normal_angle_deg':theta,'normal_max_abs':maxabs(approx,n),'normal32_max_abs':maxabs(alt,n),'unit_error':abs(norm(n)-1.),'normal_vs_geometry_deg':angle(ngeo,n),'footprint_abs':abs(est-fp),'footprint32_abs':abs(est2-fp),'paint32_abs':abs(mat-32.)}
                prefix=(run,t,*q,group,k)
                row=(*prefix,*p,*dx,*dy,*n,fp,mat,norm(rawn),int(dot(rawn,p)>0),facing,*approx,*alt,est,est2,*metrics.values())
                rows0.append(row)
                for label in ('all',group,*[name for name,a in sets.items()if q in a]):
                    for name,value in metrics.items():
                        if value is not None:bins[run,t,label,name].append(value)
                # Visible extrapolation controls. No offscreen lanes or synthetic frame samples.
                for axis,d,base in [('x',dx,4),('y',dy,7)]:
                    xx,yy=q
                    low=(xx&~1,yy)if axis=='x'else(xx,yy&~1)
                    high=(low[0]+1,yy)if axis=='x'else(xx,low[1]+1)
                    if low not in pos or high not in pos:
                        sums[run,t,axis,'outside_target'].append(None)
                        edges.append((*prefix,axis,'outside_target','','','','','','','','',''))
                        continue
                    first=obs[run,t,low];last=obs[run,t,high]
                    a=words(first);b=words(last)
                    t0=qualify(a[0]);t1=qualify(b[0])
                    if t0 is None or t1 is None:
                        sums[run,t,axis,'different_receiver'].append(None)
                        edges.append((*prefix,axis,'different_receiver','','','','','','','','',''))
                        continue
                    name='same_triangle'if t0==t1 else 'other_triangle'
                    pair=tuple(vf(uf(b[i])-uf(a[i]))for i in (1,2,3))
                    err=maxabs(pair,d)
                    bitmask=sum((fu(pair[j])!=v[base+j])<<j for j in range(3))
                    m=(err,bitmask)
                    sums[run,t,axis,name].append(m)
                    edges.append((*prefix,axis,name,t0,t1,*pair,bitmask,err,edge,border))
    metrics0='local_vs_model normal_angle_deg normal_max_abs normal32_max_abs unit_error normal_vs_geometry_deg footprint_abs footprint32_abs paint32_abs'
    put('consistency.csv','run rep x y group first lx ly lz dx0 dx1 dx2 dy0 dy1 dy2 nx ny nz footprint paintW cross_norm flipped facing cpu_nx cpu_ny cpu_nz f32_nx f32_ny f32_nz cpu_fp f32_fp '+metrics0,rows0)
    put('consistency_stats.csv','run rep scope metric count min median p95 max',[(*k,len(v),*stats(v))for k,v in sorted(bins.items())])
    put('neighbors.csv','run rep x y group first axis relation first_low first_high neighbor_0 neighbor_1 neighbor_2 unequal_mask max_abs diagonal_px boundary_px',edges)
    score=[]
    for k,v in sorted(sums.items()):
        eligible=[p for p in v if p is not None]
        score.append((*k,len(v),len(eligible),sum(int(p[1]==0)for p in eligible),sum(int(p[0]==0.)for p in eligible),*stats([p[0]for p in eligible])))
    put('neighbor_counts.csv','run rep axis relation targets compared equal_bits equal_values min median p95 max',score)
    print('recorded N checks',len(rows0),'visible neighbor comparisons and unpaired',len(edges))
if __name__=='__main__':solve()
