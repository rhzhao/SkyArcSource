from pathlib import Path
import zlib,struct,math,collections
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
F=D/'stock/frozen'
def scan(i,start,stop):
    dec=zlib.decompressobj()
    path=F/f'graphics/assets/atlas{152 if i in (3,4,6) else 150}/{i:02d}.z'
    buf=b''; off=0; j=0
    with path.open('rb') as f:
        while True:
            buf=buf[off:]+dec.decompress(f.read(131072)); off=0
            if j==0:
                assert buf[:8]==b'KOVIK005'
                n,nv,ni=struct.unpack_from('<3I',buf,8)
                off=20
            while j<min(n,stop) and off+66<=len(buf):
                m,d,k=buf[off:off+3]
                if j>=start and d==0 and k not in [24,25,26,27,28,31,46,47,51,52]:
                    yield j,k,buf[off+3:off+6],struct.unpack_from('<%df'%(m*3),buf,off+6)
                j+=1; off+=6+12*m+12*(24<=k<=27)
            if j>=min(n,stop) or dec.eof: break

import numpy as np
from math import sin,cos,radians
def unit(v):
    return v/np.linalg.norm(v,axis=-1,keepdims=True)
# Survey pose, camera 0. Same path for both periods. Use double precision to
# evaluate source triangles, then round candidate t to f32 at the model input.
def setup(leg,offset=0.):
    x,y,z,yaw,pitch={13:(2910,580,-1630,-8,22),6:(2930,195,-706,3,19),7:(2670,263,-3196,-19,15)}[leg]
    z-={13:184,6:183,7:185}[leg]*offset
    a,b=radians(yaw),radians(pitch)
    fw=np.array([sin(a)*cos(b),-sin(b),-cos(a)*cos(b)])
    right=np.array([cos(a),0.,sin(a)])
    up=np.cross(right,fw)
    eye=np.array([x,y,z])-36*fw
    def uv(p):
        rel=p-eye
        q=np.dot(rel,fw)
        t=np.tan(radians(21.5))*q
        return np.stack((np.dot(rel,right)/(t*(1536/1081)),np.dot(rel,up)/t,q),axis=-1)
    return eye,uv

def load(i,start,stop):
    rows=[]; ids=[]; color=[]
    for j,k,rgb,t in scan(i,start,stop):
        if len(t)==12:
            rows.append(t[:9]); ids.append((j,0,k)); color.append(tuple(rgb))
            rows.append(t[:3]+t[6:]); ids.append((j,1,k)); color.append(tuple(rgb))
        else:
            rows.append(t); ids.append((j,0,k)); color.append(tuple(rgb))
    a=np.array(rows).reshape(-1,3,3)
    n=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0])
    valid=np.sum(n*n,axis=1)>1e-10
    return a[valid],np.array(ids)[valid],np.array(color)[valid],unit(n[valid])

def primary(leg,a,ids,n):
    eye,uv=setup(leg)
    p=a.mean(axis=1)
    screen=uv(p)
    d=np.linalg.norm(p-eye,axis=-1)
    side=np.max(abs(screen[:,:2]),axis=-1)
    v=unit(p-eye)
    g=np.isin(ids[:,2],[32,37,63])&(side<1)&(screen[:,2]>.55)&(d<3200)&(abs(np.sum(v*n,axis=-1))>0.04)
    return p,d,screen,np.flatnonzero(g)

# Double-precision, two-sided, direct source-triangle test. Local district
# subset only. Bins are acceleration for this script, no camera culling.
def tracer(a):
    step=20.
    ao=a[:,0]
    ab=a[:,1]-ao; ac=a[:,2]-ao
    lo=np.floor(a.min(axis=1)/step).astype(int); hi=np.floor(a.max(axis=1)/step).astype(int)
    bins=collections.defaultdict(list)
    for j, ((x,y,z),(u,v,w)) in enumerate(zip(lo.tolist(),hi.tolist())):
        for xi in range(x,u+1):
            for yi in range(y,v+1):
                for zi in range(z,w+1): bins[xi,yi,zi].append(j)
    def trace(o,r,tmin,tmax):
        t0,t1=tmin,tmax
        for j in range(3):
            if abs(r[j])<1e-12: continue
            d0,d1=(dims[:,j]-o[j])/r[j]
            t0=max(t0,min(d0,d1)); t1=min(t1,max(d0,d1))
        if t1<t0: return []
        tt=[t0,t1]
        for j in range(3):
            if abs(r[j])<1e-12: continue
            a0,a1=sorted([(o[j]+r[j]*s)/step for s in (t0,t1)])
            tt.extend((np.arange(math.ceil(a0),math.floor(a1)+1)*step-o[j])/r[j])
        tt=np.array(sorted(tt))
        cells=np.floor((o+np.outer((tt[1:]+tt[:-1])/2,r))/step).astype(int)
        keys=set()
        for c in cells.tolist(): keys.update(bins.get(tuple(c),()))
        if not keys:return []
        ii=np.array(list(keys))
        p=np.cross(r,ac[ii]); dot=lambda a,b: np.einsum('ij,ij->i',a,b)
        det=dot(ab[ii],p)
        v=o-ao[ii]; q=np.cross(v,ab[ii])
        with np.errstate(divide='ignore',invalid='ignore'):
            x=dot(v,p)/det; y=np.einsum('ij,j->i',q,r)/det; z=dot(ac[ii],q)/det
        g=(abs(det)>1e-10)&(x>=0)&(y>=0)&(x+y<=1)&(z>=tmin)&(z<=tmax)
        return sorted(zip(z[g].astype('f').tolist(),ii[g].tolist()))
    dims=np.array([a.min(axis=(0,1)),a.max(axis=(0,1))])
    return trace

def shoot(eye,uv,a,ids,n,trace,j):
    p=a[j].mean(axis=0)
    v=unit(p-eye); d=float(np.linalg.norm(p-eye)); normal=n[j].copy()
    if normal@v>0.: normal*=-1
    r=v-2*(v@normal)*normal; o=p+0.11*normal
    t=max(0.,min(1.,(d-650)/1800.)); reach=1100-600*t*t*(3-2*t)
    hits=trace(o,r,.11,reach)
    return p,v,d,o,r,reach,hits
