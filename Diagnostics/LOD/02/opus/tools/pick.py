"""Which triangle does each pixel show? pick.py loddir serial tau x,y,w,h  (tau 0 = source)
Software z-buffer of the city pages only: no trees, cars of the traffic system or terrain."""
import numpy as np,sys
np.seterr(all="ignore")
R='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/'
W,H=1536,1081
def view(s):
    a=next(l for l in open('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/data/views.csv') if l.startswith(str(s)+',')).split(',')
    return np.array(a[3:6],float),np.array(a[6:9],float),np.array([int(x,16) for x in a[9].split()],np.uint32).view('f').reshape(4,4).astype(float)
class Page: pass
def load(d,i):
    b=np.memmap(f'{d}/page{i:02d}.lod','I','r');n,m,k,l,_,_,e,_=map(int,b[2:10]);P=Page();P.id=i
    P.c=b[10:10+18*n].reshape(-1,18);P.f=P.c.view('f');o=10+18*n;P.t=b[o:o+m*4].reshape(-1,4);o+=4*m
    P.p=b[o:o+k*3].view('f').reshape(-1,3);o+=k*3
    P.sample=b[o:o+l];x=b[o+l:].reshape(-1,4);P.sample=np.r_[P.sample,x[:,0]];P.ntint=e;P.tint=x[:,1:].view('f')
    r=np.memmap(R+'data/pages/page%02d.bin'%i,'I','r');P.v=r[5:5+11*int(r[2])].view('f').reshape(-1,11);return P
def cut(P,eye,tau):
    f=P.f
    if tau==0: return P.c[:,16]==0
    k=H*2.8239129/2/tau
    def ok(j,q):
        with np.errstate(invalid='ignore'): return f[:,q]*k<=np.maximum(.55,np.linalg.norm(f[:,j:j+3]-eye,axis=1)-f[:,j+3])
    return ok(4,12)&~ok(8,13)
def proj(p,V):
    o,e,m=V;q=(p-o)@m[:3]+m[3];w=q[...,3:];return np.concatenate([q[...,:1]/w*W/2+W/2,H/2-q[...,1:2]/w*H/2,w],-1)
def corners(P,ids):
    """positions of triangle ids, fixed ones refer to source vertices"""
    t=P.t[ids];fix=t[:,3]==0xffffffff;x=np.empty((len(t),3,3))
    x[~fix]=P.p[t[~fix,:3]];x[fix]=P.v[t[fix,:3]][:,:,:3];return x
def attr(P,i):
    t=P.t[i]
    if t[3]==0xffffffff: return P.v[t[0],3:].copy(),'fixed'
    a=P.v[P.sample[t[3]],3:].copy();k=int(t[3])-(len(P.sample)-P.ntint)
    if k>=0:a[3:6]=P.tint[k]
    return a,'tint' if k>=0 else 'page'
def raster(d,s,tau,box,pages=range(23),sub=1):
    V=view(s);x0,y0,w,h=box;w*=sub;h*=sub
    z=np.full((h,w),np.inf);who=np.full((h,w,3),-1);load_=[load(d,i) for i in pages]
    for P in load_:
        c=P.f[:,:3].astype(float);r=P.f[:,3];q=(c-V[0])@V[2][:3]+V[2][3];dep=q[:,3]
        k=cut(P,V[1],tau)&(dep>-r)
        q3=proj(c,V);rad=r*H*1.5/np.maximum(dep-r,.5)*1.3+2
        near=dep<r*2
        k&=near|((q3[:,0]+rad>x0)&(q3[:,0]-rad<x0+box[2])&(q3[:,1]+rad>y0)&(q3[:,1]-rad<y0+box[3]))
        for ci in np.where(k)[0]:
            a,n=int(P.c[ci,14]),int(P.c[ci,15]);ids=np.arange(a,a+n);x=corners(P,ids);u=proj(x,V)
            good=(u[:,:,2]>.5).all(1);good&=(u[:,:,0].max(1)>x0)&(u[:,:,0].min(1)<x0+box[2])&(u[:,:,1].max(1)>y0)&(u[:,:,1].min(1)<y0+box[3])
            for j in np.where(good)[0]:
                g=u[j].copy();g[:,0]=(g[:,0]-x0)*sub-.5;g[:,1]=(g[:,1]-y0)*sub-.5
                lo=np.maximum(np.ceil(g[:,:2].min(0)),0).astype(int);hi=np.minimum(np.floor(g[:,:2].max(0)),[w-1,h-1]).astype(int)
                if (hi<lo).any(): continue
                X,Y=np.meshgrid(np.arange(lo[0],hi[0]+1),np.arange(lo[1],hi[1]+1))
                (ax,ay),(bx,by),(cx,cy)=g[:,:2];D=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay)
                if abs(D)<1e-12: continue
                l1=((X-ax)*(cy-ay)-(cx-ax)*(Y-ay))/D;l2=((bx-ax)*(Y-ay)-(X-ax)*(by-ay))/D
                inside=(l1>=0)&(l2>=0)&(l1+l2<=1)
                if not inside.any(): continue
                iz=(1-l1-l2)/g[0,2]+l1/g[1,2]+l2/g[2,2];zz=1/iz
                sz=z[lo[1]:hi[1]+1,lo[0]:hi[0]+1];b=inside&(zz<sz-1e-6);sz[b]=zz[b]
                who[lo[1]:hi[1]+1,lo[0]:hi[0]+1][b]=[P.id,ci,ids[j]]
    return z,who,{P.id:P for P in load_},V
def normal(P,ids,eye):
    x=corners(P,ids);n=np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0]);L=np.linalg.norm(n,axis=1);n/=np.maximum(L,1e-30)[:,None]
    s=np.sign(((eye-x.mean(1))*n).sum(1));return n*np.where(s==0,1,s)[:,None],L/2,x
if __name__=='__main__':
    d,s,tau,b=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),tuple(map(int,sys.argv[4].split(',')))
    z,who,P,V=raster(R+'data/'+d,s,tau,b)
    import collections
    k=collections.Counter(map(tuple,who[z<np.inf].tolist()))
    print('covered',(z<np.inf).mean())
    agg=collections.defaultdict(lambda:[0,set(),set(),0.])
    for (p,c,t),n in k.items():
        a,kind=attr(P[p],t);key=(p,int(P[p].c[c,16]),tuple(np.round(a[:3],2)),tuple(np.round(a[3:7],3)),float(a[7]),kind);g=agg[key];g[0]+=n;g[1].add(c);g[2].add(t);g[3]=max(g[3],float(P[p].f[c,12]))
    print('px  page level raw_normal rgb+k part kind clusters tris max_err')
    for key,g in sorted(agg.items(),key=lambda x:-x[1][0])[:14]: print(g[0],*key,len(g[1]),len(g[2]),round(g[3],3))
    m=np.isfinite(z);print('depth',np.percentile(z[m],[5,50,95]))
