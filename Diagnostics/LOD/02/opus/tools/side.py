"""For long thin strips on walls: where does the kept vertical face lie? 0 = inner plane (at the wall), 1 = outer plane. side.py page tau-level dirs..  uses a uniform error cut"""
from pick import *
import collections
pg=int(sys.argv[1]);err=float(sys.argv[2]);S=load(R+'data/lod_base',pg)
def parts_(P,sel):
    ids=np.concatenate([np.arange(P.c[c,14],P.c[c,14]+P.c[c,15]) for c in np.where(sel)[0]]);t=P.t[ids];ids=ids[t[:,3]!=0xffffffff];t=P.t[ids];return ids,t
ids,t=parts_(S,S.c[:,16]==0);par={}
def f(i):
    while par.setdefault(i,i)!=i: par[i]=par[par[i]];i=par[i]
    return i
for a,b,c in t[:,:3].tolist(): par[f(b)]=f(a);par[f(c)]=f(a)
g=collections.defaultdict(list)
for i,v in enumerate(t[:,0].tolist()): g[f(v)].append(i)
strips={}
for k,q in g.items():
    if len(q)!=10: continue
    x=S.p[t[q,:3]].astype(float);e=x-np.roll(x,1,1);L=np.linalg.norm(e,axis=2);l=L.max()
    if l<1: continue
    ax=e.reshape(-1,3)[L.ravel().argmax()]/l
    if abs(ax[1])>.05: continue
    n=np.array([-ax[2],0,ax[0]]);n/=np.linalg.norm(n);d=x.reshape(-1,3)@n;w=np.ptp(d);h=np.ptp(x[...,1])
    if not(.08<w<.4 and .08<h<.4): continue
    strips[k]=(n,d.min(),w,x.reshape(-1,3).mean(0),l,h)
# which side touches a wall: any other large vertical triangle within 0.1 m of that plane, parallel
X=S.p[t[:,:3]].astype(float);N=np.cross(X[:,1]-X[:,0],X[:,2]-X[:,0]);A=np.linalg.norm(N,axis=1);big=np.where((A>8)&(abs(N[:,1])<.05*A))[0];BN=N[big]/A[big,None];B0=(X[big,0]*BN).sum(1);lo=X[big].min(1)-.3;hi=X[big].max(1)+.3
side={}
for k,(n,d0,w,m,l,h) in strips.items():
    o=((m>lo)&(m<hi)).all(1)&(abs(BN@n)>.98)
    if not o.any(): continue
    s=np.sign(BN[o]@n);pl=B0[o]*s; u=(pl-d0)/w
    near=[(abs(a),a,b) for a,b in zip(u,s) if -.6<a<1.6]
    if not near: continue
    _,a,b=min(near,key=lambda r:min(abs(r[1]),abs(r[1]-1)));side[k]=b   # outward along +n if b>0
print('page',pg,'error',err,'strips on walls',len(side))
for d in sys.argv[3:]:
    P=load(R+'data/'+d,pg);assert len(P.p)==len(S.p);_,q=parts_(P,(P.f[:,12]<=err)&(P.f[:,13]>err));c=collections.Counter();by=collections.defaultdict(list)
    for v in q[:,:3].tolist():
        k=f(v[0]) if v[0] in par else None
        if k in side: by[k].append(v)
    for k in side:
        n,d0,w,m,l,h=strips[k]
        if k not in by: c['gone']+=1;continue
        x=P.p[np.array(by[k])].astype(float);nn=np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0]);a=np.linalg.norm(nn,axis=1);v=a>1e-9;up=abs(nn[:,1])/np.maximum(a,1e-12);u=(x@n-d0)/w
        if side[k]<0:u=1-u
        vert=v&(up<.5)&(a>.3*l*h)
        if not vert.any(): c['flat horizontal sheet']+=1;continue
        o=u[vert].mean(1).max();c['outer face kept' if o>.8 else 'inner face only' if o<.2 else 'slanted']+=1
    print(f'  {d:14}',{k:f'{100*n/len(side):.1f}%' for k,n in c.most_common()})
