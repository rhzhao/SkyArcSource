"""Why is a pixel of the cut darker than the source? split.py loddir serial tau box material sunx,suny,sunz offset
tilt = facing change, shadow = original triangles hit by a sun ray from the simplified point."""
from pick import *
d,s,tau,b=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),tuple(map(int,sys.argv[4].split(',')))
pg=[int(x) for x in sys.argv[5].split(',')];mat=float(sys.argv[6]);sun=np.array([float(x) for x in sys.argv[7].split(',')]);sun/=np.linalg.norm(sun);off=float(sys.argv[8])
z0,w0,P,V=raster(R+'data/'+d,s,0,b,pg);z1,w1,_,_=raster(R+'data/'+d,s,tau,b,pg)
inv=np.linalg.inv(np.column_stack([V[2][:,0],V[2][:,1],V[2][:,3]])[:3].T)
def point(x,y,z):
    m=V[2];nx,ny=(x+.5-W/2)/(W/2),(H/2-y-.5)/(H/2);A=np.array([m[:3,0],m[:3,1],m[:3,3]]);r=np.array([nx*z-m[3,0],ny*z-m[3,1],z-m[3,3]]);return np.linalg.solve(A,r)+V[0]
p=pg[0];Q=P[p];lv0=np.where(Q.c[:,16]==0)[0]
pts=[(x,y) for y,x in zip(*np.where(np.isfinite(z0)&np.isfinite(z1)))]
keep=[]
for x,y in pts:
    a,c,t=w0[y,x];q,e,u=w1[y,x]
    if a==p and q==p and attr(Q,t)[0][6]==mat and attr(Q,u)[0][6]==mat: keep.append((x,y,t,e,u))
C=np.array([point(x+b[0],y+b[1],z1[y,x])+[0,.12,0] for x,y,*_ in keep]);mid=C.mean(0);rad=np.linalg.norm(C-mid,axis=1).max()+60
cs=[c for c in lv0 if np.linalg.norm(np.cross(Q.f[c,:3]-mid,sun))<rad+Q.f[c,3]]
ids=np.concatenate([np.arange(Q.c[c,14],Q.c[c,14]+Q.c[c,15]) for c in cs]);T=corners(Q,ids);A,E,F=T[:,0],T[:,1]-T[:,0],T[:,2]-T[:,0];h=np.cross(sun,F);det=(E*h).sum(1);good=abs(det)>1e-12
def hit(o):
    sv=o-A;u=(sv*h).sum(1)/det;qv=np.cross(sv,E);v=(qv@sun)/det;t=(F*qv).sum(1)/det
    k=good&(u>=0)&(v>=0)&(u+v<=1)&(t>1e-4);return t[k].min() if k.any() else np.inf
rows=[]
for (x,y,t,e,u),o in zip(keep,C):
    n0,a0,_=normal(Q,[t],V[1]);n1,a1,X=normal(Q,[u],V[1]);o0=point(x+b[0],y+b[1],z0[y,x])
    L=np.linalg.norm(X[0]-np.roll(X[0],1,0),axis=1).max()
    rows.append([np.degrees(np.arccos(np.clip(n0[0]@n1[0],-1,1))),max(0,n0[0]@sun),max(0,n1[0]@sun),hit(o0+np.array([0,.12,0])+sun*off),hit(o+sun*off),a1[0]**.5,2*a1[0]/L,Q.f[e,12],Q.c[e,16],a0[0]**.5,abs((o-o0)@n0[0])])
r=np.array(rows);np.save(R+f'tmp/split_{d.split("/")[-1]}_{s}_{tau}.npy',np.c_[[k[:2] for k in keep],r])
pc=lambda v:np.round(np.percentile(v,[5,25,50,75,95,100]),3)
print(d,'tau',tau,len(r),'px  levels',dict(zip(*np.unique(r[:,8],return_counts=True))),'own error',np.unique(np.round(r[:,7],3)))
for n,v in [('tilt deg',r[:,0]),('new sqrt(area) m',r[:,5]),('new width m',r[:,6]),('old sqrt(area) m',r[:,9]),('surface offset m',r[:,10]),('shade price tilt*sqrt(area)*.5',2*np.sin(np.radians(r[:,0]/2))*r[:,5]*.5),('|d N.L|',abs(r[:,1]-r[:,2]))]: print(f'{n:32}',pc(v))
lit0=(r[:,1]>0)&~np.isfinite(r[:,3]);lit1=(r[:,2]>0)&~np.isfinite(r[:,4])
self_=(r[:,2]>0)&np.isfinite(r[:,4])&(r[:,1]>0)&~np.isfinite(r[:,3])
print('lit source',lit0.sum(),'lit cut',lit1.sum(),'| lit in source, cut ray blocked by original:',self_.sum(),'| facing alone flips',((r[:,1]>0)!=(r[:,2]>0)).sum())
if self_.any(): print('distance to the blocker m',pc(r[self_,4]))
