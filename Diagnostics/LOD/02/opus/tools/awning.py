"""Connected parts of the cart, source and cut. awning.py loddir page x,y,z radius tau"""
from pick import *
d,pg=sys.argv[1],int(sys.argv[2]);V=view(325);P=load(R+'data/'+d,pg)
box=(1130,538,26,22)
if len(sys.argv)>3: mid=np.array([float(x) for x in sys.argv[3].split(',')])
else:
    z,w,PP,_=raster(R+'data/'+d,325,0,box,[pg]);t=[k for k in set(w[...,2][w[...,2]>=0].tolist()) if abs(attr(PP[pg],k)[0][3]-.46)<.02 and abs(attr(PP[pg],k)[0][4]-.203)<.01]
    mid=corners(PP[pg],np.array(t)).reshape(-1,3).mean(0)
print('centre',mid.round(2),'distance',np.linalg.norm(mid-V[1]).round(1),'pixel m',(np.linalg.norm(mid-V[1])/1526.3).round(3))
for tau in (0,float(sys.argv[4]) if len(sys.argv)>4 else .5):
    k=np.where(cut(P,V[1],tau)&(np.linalg.norm(P.f[:,:3]-mid,axis=1)<P.f[:,3]+4))[0]
    ids=np.concatenate([np.arange(P.c[c,14],P.c[c,14]+P.c[c,15]) for c in k]);X=corners(P,ids);own=np.repeat(P.f[k,12],P.c[k,15])
    m=(np.linalg.norm(X.mean(1)-mid,axis=1)<4);ids,X,own=ids[m],X[m],own[m]
    key={};par=list(range(len(ids)))
    def f(i):
        while par[i]!=i:i=par[i]
        return i
    for i,x in enumerate(X):
        for q in x:
            q=tuple(q)
            if q in key: par[f(i)]=f(key[q])
            else: key[q]=i
    g={}
    for i in range(len(ids)): g.setdefault(f(i),[]).append(i)
    print('tau',tau,'parts',len(g),'tris',len(ids),'errors',np.unique(own.round(3)))
    for q in sorted(g.values(),key=lambda q:-X[q].reshape(-1,3)[:,1].max()):
        a=attr(P,ids[q[0]]);x=X[q].reshape(-1,3);n=np.cross(X[q][:,1]-X[q][:,0],X[q][:,2]-X[q][:,0]);ar=np.linalg.norm(n,axis=1).sum()/2
        print(f'  {len(q):3d} tris',a[1],'rgb',a[0][3:6].round(3),'k',a[0][6],'size',np.ptp(x,axis=0).round(2),'centre-mid',(x.mean(0)-mid).round(2),'area',ar.round(2))
