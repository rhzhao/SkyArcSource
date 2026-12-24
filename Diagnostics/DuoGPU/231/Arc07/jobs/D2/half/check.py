"""Cross-check against D3 commands, D1 owner maps, X1 crop. Read-only on peers."""
import csv, zlib, numpy as np
from pathlib import Path
J=Path('../..'); O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1')
rd=lambda p:list(csv.DictReader(open(p)))
W,H=1536,1081
d3={r['serial']:r for r in rd(J/'D3/facade.csv')}; k=('f_tiles','f_tris','f_draws','h_tiles','h_tris','h_draws')
for n in('all64','all32'):
    f=rd(f'frames-{n}.csv'); bad=[r['serial']for r in f if any(r[x]!=d3[r['serial']][x]for x in k)]
    print('D3 submission counts',n,len(f),'frames, mismatched',len(bad)); assert not bad and len(f)==690
tris={int(r['page']):int(r['triangles'])for r in rd(O/'pages.csv')}; base=[0]
for p in range(1,23): base.append(base[-1]+tris[p])
base=np.array(base); tiles=rd(O/'tiles.csv')
keep=np.zeros(base[-1],bool)
for t in tiles:
    a=base[int(t['page'])-1]; i=int(t['tile']); keep[a+int(t['first_index'])//3:a+int(t['end_index'])//3]=((i^(i>>3))&1)==0
rdmap=lambda tag,s,arm:np.fromfile(f'tmp/{tag}-{s}-{arm}.bin','<u4').reshape(H,W)
tg=np.fromfile('tmp/tags.bin','i1')
tagof=lambda v:np.where(v!=0xffffffff,tg[np.minimum(v,len(tg)-1)],-1); side=lambda v:np.where(v!=0xffffffff,keep[np.minimum(v,len(tg)-1)],False)
dt=np.dtype([('page','u1'),('k','u1'),('tag','i1'),('draw','u1'),('ix','<u4'),('z','<f4')])
for s in(325,565,595,601,610):
    a=np.frombuffer(zlib.decompress((J/f'D1/data/owner-{s}.le.z').read_bytes()),dt).reshape(H,W)
    d=np.where(a['page']>0,base[np.maximum(a['page'].astype(int),1)-1]+a['ix'].astype(np.int64)//3,0xffffffff)
    m=rdmap('pick64',s,'F'); print('D1 owner map',s,'covered',int((d!=0xffffffff).sum()),'different pixels',int((d!=m).sum()),'coverage differs',int(((d!=0xffffffff)!=(m!=0xffffffff)).sum()),'material differs',int((tagof(d)!=tagof(m)).sum()),'mask side differs',int((side(d)!=side(m)).sum()))
s=dict(np.load(J/'X1/sample.npz')); cx,cy=s['crop']; X,Y=128,96
gid=base[np.maximum(s['page'],1)-1]+s['first']//3
def vis(mask):
    ii=np.flatnonzero(mask); q=s['y'][ii]*X+s['x'][ii]; z=np.zeros(X*Y,'f4'); np.maximum.at(z,q,s['z'][ii]); ok=s['z'][ii]==z[q]
    v=np.full(X*Y,-1); np.maximum.at(v,q[ok],ii[ok]); return v,z
def show(label,F,Hh):
    vf,zf=vis(F); vh,zh=vis(Hh); g=lambda v:np.where(v>=0,gid[s['tid'][np.maximum(v,0)]],-1); a,b=g(vf),g(vh); tag=lambda v:np.where(v>=0,s['tag'][s['tid'][np.maximum(v,0)]],-1)
    sw=(b>=0)&(a!=b); wall=lambda v:np.isin(tag(v),(40,43,44))
    dep=.55/zh[sw]-.55/zf[sw]
    print(label,dict(f_px=int((a>=0).sum()),h_px=int((b>=0).sum()),same=int(((a>=0)&(a==b)).sum()),swap=int(sw.sum()),hole=int(((a>=0)&(b<0)).sum()),f_wall=int(wall(vf).sum()),h_wall=int(wall(vh).sum()),new_wall=int((wall(vh)&sw).sum()),tag_changed=int(((tag(vf)!=tag(vh))&sw).sum()),depth_m_median=round(float(np.median(dep)),3)if sw.any()else None))
    return a.reshape(Y,X),b.reshape(Y,X)
kt=keep[gid[s['tid']]]
xf,xh=show('X1 opaque subset',np.ones(len(kt),bool),kt)
show('  control, inverted mask',np.ones(len(kt),bool),~kt)
c=(slice(cy,cy+Y),slice(cx,cx+X))
for tag in('pick32','pick64'):
    F,Hm=[rdmap(tag,325,a)[c].astype(np.int64)for a in'FH']
    dom=np.unique(gid[s['tid']])
    for n,full,sub in(('F',F,xf),('H',Hm,xh)):
        in_=np.isin(full,dom); print(tag,n,'crop pixels owned by an X1 triangle',int(in_.sum()),'of',X*Y,'same owner as X1',int((full[in_]==sub[in_]).sum()))
    cov=lambda m:m!=0xffffffff
    print(tag,'full facade crop',dict(f_px=int(cov(F).sum()),h_px=int(cov(Hm).sum()),same=int((cov(F)&(F==Hm)).sum()),swap=int((cov(Hm)&(F!=Hm)).sum()),hole=int((cov(F)&~cov(Hm)).sum())))

# The few skipped near-crossing triangles: clip against all planes, expect nothing on screen.
import re,json
left=0;n=0
for l in open('check/near.log'):
    m=re.search(r'(\[\[.*\]\])',l)
    if not m or 'tri' not in l: continue
    n+=1;P=json.loads(m[1])
    for f in(lambda c:c[2]+c[0],lambda c:c[2]-c[0],lambda c:c[2]+c[1],lambda c:c[2]-c[1],lambda c:c[2]-.55):
        Q=[]
        for a,b in zip(P,P[1:]+P[:1]):
            u,v=f(a),f(b)
            if u>=0:Q.append(a)
            if(u>=0)!=(v>=0):t=u/(u-v);Q.append([x+t*(y-x)for x,y in zip(a,b)])
        P=Q
        if not P:break
    left+=bool(P)
print('near-crossing triangles',n,'left on screen after exact clipping',left); assert n==28
