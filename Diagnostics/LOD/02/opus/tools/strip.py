"""World point of the light strip in a box, then the parts there in several hierarchies. strip.py serial box page r,g,b radius tau dirs..."""
from pick import *
s=int(sys.argv[1]);b=tuple(map(int,sys.argv[2].split(',')));pg=int(sys.argv[3]);rgb=np.array([float(x) for x in sys.argv[4].split(',')]);rad=float(sys.argv[5]);tau=float(sys.argv[6])
V=view(s);z,w,PP,_=raster(R+'data/lod_base',s,0,b,[pg]);t=[k for k in set(w[...,2][w[...,2]>=0].tolist()) if abs(attr(PP[pg],k)[0][3:6]-rgb).max()<.02]
mid=np.median(corners(PP[pg],np.array(t)).mean(1),axis=0);px=np.linalg.norm(mid-V[1])/1526.3;print('point',mid.round(2),'pixel m',px.round(3))
for d,ta in [("lod_base",0)]+[(d,tau) for d in sys.argv[7:]]:
    P=load(R+'data/'+d,pg);k=np.where(cut(P,V[1],ta)&(np.linalg.norm(P.f[:,:3]-mid,axis=1)<P.f[:,3]+rad))[0]
    ids=np.concatenate([np.arange(P.c[c,14],P.c[c,14]+P.c[c,15]) for c in k]);X=corners(P,ids);own=np.repeat(P.f[k,12],P.c[k,15]);par=list(range(len(ids)));key={}
    def f(i):
        while par[i]!=i:i=par[i]
        return i
    for i,x in enumerate(X):
        for q in map(tuple,x):
            if q in key: par[f(i)]=f(key[q])
            else: key[q]=i
    g={}
    for i in range(len(ids)): g.setdefault(f(i),[]).append(i)
    print('==',d,'tau',ta)
    for q in g.values():
        x=X[q].reshape(-1,3);a=attr(P,ids[q[0]])
        from_=min(np.linalg.norm(v-mid) for v in x.reshape(-1,3,3).mean(1))
        if from_>rad or abs(a[0][3:6]-rgb).max()>.06: continue
        n=np.cross(X[q][:,1]-X[q][:,0],X[q][:,2]-X[q][:,0]);ar=np.linalg.norm(n,axis=1)/2;long=np.linalg.norm(x-np.roll(x,1,0),axis=1).max()
        up=abs(n[:,1])/np.maximum(np.linalg.norm(n,axis=1),1e-12)
        print(f'  {len(q):3d} tris',a[1],'k',a[0][6],'size',np.ptp(x,axis=0).round(2),'long',long.round(2),'area up-facing',ar[up>.7].sum().round(2),'side',ar[up<=.7].sum().round(2),'err',own[q].max().round(3))
