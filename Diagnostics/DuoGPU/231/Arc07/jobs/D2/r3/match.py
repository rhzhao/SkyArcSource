"""W0 at 325 against X1/sample.npz: page, triangle, depth winner, exact ties. Read-only on peers."""
import csv,json,zlib,numpy as np
from pathlib import Path
J=Path('../..');rd=lambda p:list(csv.DictReader(open(p)))
s=dict(np.load(J/'X1/sample.npz',allow_pickle=False));X,Y=128,96;W,H=1536,1081;cx,cy=map(int,s['crop'])
draws=[r for r in rd('../r2/draws.csv')if r['serial']=='325'];gone=[r for r in draws if r['tilebox_off']=='1']
key=lambda r:(int(r['page']),int(r['first']),int(r['end']))
assert [key(r)for r in gone]==[key(r)for r in rd('mask.csv')if r['serial']=='325']==[key(r)for r in rd('../r2/skip_mask.csv')if r['serial']=='325']
def draw_of(pg,ix):
    o=np.full(len(pg),-1)
    for k,r in enumerate(draws):p,a,b=key(r);o[(pg==p)&(ix>=a)&(ix<b)]=k
    return o
T=len(s['tid']);tri=draw_of(s['page'][1:],s['first'][1:]);assert (tri>=0).all()
G=np.array([r['tilebox_off']=='1'for r in draws])
q=s['y']*X+s['x'];z=np.zeros(X*Y,'f4');np.maximum.at(z,q,s['z']);top=s['z']==z[q];v=np.full(X*Y,-1);np.maximum.at(v,q[top],np.flatnonzero(top))
won=v[v>=0];tid=s['tid'];dt=tri[tid-1]
out=dict(w0_draws=[key(r)for r in gone],w0_tris=sum(int(r['tris'])for r in gone),x1_pages=sorted(set(s['page'][1:].tolist())),
 x1_triangles=len(tri),x1_triangles_in_w0=int(G[tri].sum()),x1_samples=T,x1_samples_in_w0=int(G[dt].sum()),x1_winners=len(won),x1_winners_in_w0=int(G[dt[won]].sum()),
 w0_pages_shared_with_x1=sorted({key(r)[0]for r in gone}&set(s['page'].tolist())))
# exact equal-depth partners at the winning depth
c=np.bincount(q[top],minlength=X*Y);t=c>1;par=np.flatnonzero(top&t[q])
same=pages=draws_x=0
for p in np.flatnonzero(t):
    k=np.flatnonzero(top&(q==p));d=set(dt[k]);draws_x+=len(d)>1;same+=len(set(s['face'][tid[k]].tolist()))==1
out.update(x1_tied_winning_pixels=int(t.sum()),tie_same_source_face=int(same),tie_across_draws=int(draws_x),tie_partners_in_w0=int(G[dt[par]].sum()))
rows=[]
for k,r in enumerate(draws):
    n=int((dt==k).sum())
    if n:rows.append((k,*key(r),int(r['tilebox_off']),int((tri==k).sum()),n,int((dt[won]==k).sum())))
with open('x1_draws.csv','w')as f:csv.writer(f).writerows([('draw','page','first','end','w0','x1_triangles','x1_samples','x1_winners')]+rows)
# full facade maps
tr={int(r['page']):int(r['triangles'])for r in rd('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/pages.csv')};base=np.cumsum([0]+[tr[i]for i in range(1,23)])
gid=base[s['page'][1:]-1]+s['first'][1:]//3;sx=np.full(X*Y,-1);sx[v>=0]=gid[tid[won]-1];sx=sx.reshape(Y,X)
cr=(slice(cy,cy+Y),slice(cx,cx+X));mk=np.dtype([('id','<u4'),('z','<f4')])
for a in('f32','f64'):
    F,N=[np.fromfile(f'tmp/325-{a}-{n}.bin',mk).reshape(H,W)for n in('F','W0')]
    assert F.tobytes()==N.tobytes()
    f=F['id'][cr].astype(np.int64);dom=np.isin(f,gid);cov=sx>=0
    pg=np.searchsorted(base,f,'right');dr=draw_of(pg.ravel(),(f-base[pg-1]).ravel()*3);assert (dr>=0).all() and not G[dr].any()
    out[a]=dict(crop_px=X*Y,facade_px=int((F['id'][cr]!=0xffffffff).sum()),same_winner_as_x1=int((f==sx).sum()),x1_winner_hidden_by_other_facade=int((cov&(f!=sx)&~dom).sum()),x1_winner_changed_inside_domain=int((cov&(f!=sx)&dom).sum()),x1_empty_filled_by_other_facade=int((~cov).sum()),f_equals_w0_owner_and_depth_full_frame=True)
    m=cov&(f==sx);zf=(F['z']*(1 if a=='f32'else .55)).astype('f4');d=np.abs(zf[cr][m].view('<i4').astype(int)-z.reshape(Y,X)[m].view('<i4').astype(int));out[a]['same_winner_depth_ulp_max']=int(d.max());out[a]['same_winner_depth_bits_equal']=int((d==0).sum())
# D1 owner map, a third implementation
dt1=np.dtype([('page','u1'),('k','u1'),('tag','i1'),('draw','u1'),('ix','<u4'),('z','<f4')]);a=np.frombuffer(zlib.decompress((J/'D1/data/owner-325.le.z').read_bytes()),dt1)
m=a['page']>0;o=draw_of(a['page'][m].astype(int),a['ix'][m].astype(int));out['d1_full_frame']=dict(px=int(m.sum()),in_w0=int(G[o].sum()),unmatched=int((o<0).sum()))
# negative controls on the X1 subset: wrong mask must be seen
def swap(kill):
    ok=~kill[dt];zz=np.zeros(X*Y,'f4');np.maximum.at(zz,q[ok],s['z'][ok]);tt=ok&(s['z']==zz[q]);vv=np.full(X*Y,-1);np.maximum.at(vv,q[tt],np.flatnonzero(tt));return int(((v>=0)&(vv!=v)).sum()),int(((v>=0)&(vv<0)).sum())
assert swap(G)==(0,0);out['controls_changed_and_new_background']={str(key(draws[k])):swap(np.arange(len(draws))==k)for k in sorted(set(dt.tolist()))}
json.dump(out,open('x1_match.json','w'),indent=1);print(json.dumps(out,indent=1))
R=rd('raster123.csv');s1=lambda k:sum(int(r[k])for r in R)
print('123 frames',{k:s1(k)for k in R[0]if k!='serial'})
Q={}
for r in rd('rays.csv'):
    if r['area']=='full_step8':x=Q.setdefault(r['ray'],[0,0,0]);x[0]+=int(r['rays']);x[1]+=int(r['meets_w0_triangle']);x[2]+=int(r['changes_if_rt_also_lost_it'])
print('rays 123 frames',Q)
M=rd('mask.csv');print('W0 tris',sum(int(r['tris'])for r in M),'also removed by H',sum(int(r['h231_also_removes_tris'])for r in M),'draws',len(M))
print('mirror changes by frame',[(r['serial'],r['mirror_px_changed_if_wrongly_dropped'])for r in R if r['mirror_px_changed_if_wrongly_dropped']!='0'])
