"""Read only. Crop the two source packets before checking triangle coverage."""
from pathlib import Path
import struct,zlib,sys,collections,hashlib
import numpy as np
base=Path(sys.argv[1])/'graphics/assets/atlas152'
def load(name):
    raw=(base/name).read_bytes()
    print(name,hashlib.sha256(raw).hexdigest())
    return zlib.decompress(raw)
def slab(b,p,d,n):
    m=struct.unpack_from('<I',b,p)[0];p+=4
    return np.frombuffer(b,d,m*n,p).reshape(m,n),p+m*n*4
def fused():
    b=load('fused.z')
    v,p=slab(b,0,'<f4',11);i,p=slab(b,p,'<u4',1)
    s,p=slab(b,p,'<f4',12);sc,p=slab(b,p,'<f4',12)
    _,p=slab(b,p,'<f4',4);_,p=slab(b,p,'<f4',11);lights,p=slab(b,p,'<f4',4)
    assert p==len(b)
    print('beacon',[(j,x.tolist(),bool(within(x[:3],s[806],12))) for j,x in enumerate(lights) if abs(x[0]-3419)<30 and abs(x[2]+3686)<25])
    print('fused',len(v),len(i)//3,len(s),len(sc))
    # Every cut face must be wholly inside this crop. Include incident faces too.
    inside=(abs(v[:,0]-3419.5)<70)&(abs(v[:,2]+3685.7)<70)
    ix=i.reshape(-1,3); idx=np.nonzero(inside[ix].any(axis=1))[0]
    t=v[ix[idx]]
    return s.copy(),sc.copy(),idx,t[:,:,:3].copy(),np.rint((t[:,0,10]-3.5)*100).astype(int),t[:,0,9].astype(int)
def district():
    b=load('06.z')
    magic,n,nv,ni=struct.unpack_from('<8s3I',b)
    assert magic==b'KOVIK005'
    out=[];p=20;nt=0
    read=struct.Struct('<3B3x3f').unpack_from
    for j in range(n):
        m,d,k,x,y,z=read(b,p)
        if (abs(x-1656.8)<38 and abs(z+2813)<38) or (abs(x-1822.3)<42 and abs(z+2633.64)<42):
            q=struct.unpack_from('<%df'%(m*3),b,p+6)
            out.append((nt,d,k,q[:9]))
            if m==4:out.append((nt+1,d,k,q[:3]+q[6:12]))
        nt+=m-2;p+=6+12*m+12*(24<=k<=27)
    assert nt*3==ni
    s,p=slab(b,p,'<f4',12)
    print('06',n,nv,nt,len(s))
    idx,d,k,q=zip(*out)
    return s.copy(),np.array(idx),np.array(q,'f').reshape(-1,3,3),np.array(d),np.array(k)
def local(t,s):
    x,y,z=np.moveaxis(t-s[:3],-1,0);a,b=s[6:8]
    return np.stack((abs(x*a+z*b),y,abs(x*b-z*a)),axis=-1)
def within(t,s,above=6):
    a=local(t,s)
    return (a<=s[3:6]+np.array([2.5,above,2.5],'f')).all(axis=-1)&(a[...,1]>=-s[4]-2.5)
def stats(title,u,t,idx,d,k):
    print(title,int(u.sum()),'detail/material',sorted(collections.Counter(zip(d[u].tolist(),k[u].tolist())).items()))
    if u.any():print('bounds',t[u].min(axis=(0,1)),t[u].max(axis=(0,1)))
def inspect(label,s,sc,idx,t,d,k,x,z):
    i={'E':806,'D':1116,'candidate':340}[label]
    b=s[i]
    assert abs(b[0]-x)<.1 and abs(b[2]-z)<.1
    print(label,'local shell',i,b)
    if label!='E':
        lights=np.fromfile(base/'06.lights','<f4').reshape(-1,4)
        print('06 beacon in metadata cut',sum(within(lights[:,:3],b,12)))
    for arr in (s,sc):
        near=(abs(arr[:,0]-x)<b[3]+4)&(abs(arr[:,2]-z)<b[5]+4)
        for j in np.nonzero(near)[0]: print('shell/screen',j,arr[j,:8],within(arr[j,:3],b,12))
    # In fused, non-district part tags have been converted with the same affine
    # transform, e.g. part=3 becomes -50. These are untagged in Mesh::cluster.
    arch=np.isin(d,[-250,-50,450,550,8150,8650])&~((d==8650)&(k==4))
    structural=arch|(~np.isin(k,[24,25,26,27,28,31,46,47,51,52])&np.isin(d,[0,1,2,3]))
    if label=='candidate':
        distance=np.hypot(s[:,0]-b[0],s[:,2]-b[2])-np.linalg.norm(s[:,[3,5]],axis=1)-np.linalg.norm(b[[3,5]])
        print('06 shell-only edge clearance',np.delete(distance,i).min())
    p=within(t,b)
    hit=structural&p.all(axis=1)&(t[:,:,1].max(axis=1)>b[1]-b[4]+1)
    solid=(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])**2).sum(axis=1)>1.e-10
    tier=np.select([(d==0)|arch,d==3,(d==2)&np.isin(k,[6,35,39,43,44]),d==2,d==1],[0,1,2,3,4],default=9)
    rt=solid&structural&(tier<3)
    stats('cut',hit,t,idx,d,k);stats('cut RT',hit&rt,t,idx,d,k)
    if label=='E':
        assert (sum(hit),sum(hit&rt))==(1750,0)
        for j in np.where((idx>=301652)&(idx<=301668))[0]:
            print('local face',idx[j],'detail',d[j],'k',k[j],'cut',hit[j],'rt',rt[j],'max Y',t[j,:,1].max())
    if label=='D': assert (sum(hit),sum(hit&rt))==(9268,2394)
    print('tiers',collections.Counter(tier[hit].tolist()),'non-solid',sum(hit&~solid))
    l=local(t,b)
    core=(l[:,:,[0,2]]<=b[[3,5]]+2.5).all(axis=2)
    remains=structural&~hit&core.any(axis=1)
    stats('old footprint retained',remains,t,idx,d,k);stats('old footprint retained RT',remains&rt,t,idx,d,k)
    for u in (hit&rt,remains&rt,remains&~rt):
        if u.any():
            a=np.where(u)[0];j=a[np.argmax(t[a,:,1].mean(axis=1))]
            print('top example',idx[j],d[j],k[j],t[j].tolist())
    tight=(l[:,:,[0,2]]<=b[[3,5]]).all(axis=2)
    remain=structural&~hit&tight.any(axis=1)
    stats('retained tight',remain,t,idx,d,k)
    stats('retained tight RT',remain&rt,t,idx,d,k)
    stats('retained high',remain&(t[:,:,1].max(axis=1)>b[1]+b[4]-.1),t,idx,d,k)
    for j in {'D':[1115,1117],'E':[805]}.get(label,[]):
        other=s[j]
        ov=hit&within(t,other).all(axis=1)&(t[:,:,1].max(axis=1)>other[1]-other[4]+1)
        local2=local(t,other)
        inside=(local2[:,:,[0,2]]<=other[[3,5]]).all(axis=(1,2))&(abs(local2[:,:,1])<=other[4]+.001).all(axis=1)
        print('other',j,'overlap',ov.sum(),'strict',sum(hit&inside),'strict RT',sum(hit&rt&inside))
        if (hit&rt&inside).any():
            h=np.where(hit&rt&inside)[0][0];print('example',idx[h],k[h],t[h].tolist())
    return hit,rt,remains
def projection(t):
    c=np.array([2392.,96.,-2968.])
    for sun,w,h,r in [([.63,.92,.42],2048,2048,2),([-.46,.162,-1.],3072,1024,1)]:
        a=np.array(sun,'f');a*=np.float32(1/np.linalg.norm(a))
        u=np.cross([0.,1.,0.],a).astype('f');u*=np.float32(1/np.linalg.norm(u))
        v=np.cross(a,u)
        uv=np.stack((u,v),axis=1).astype(float)
        dim=np.array([w,h]);off=(c@uv-dim*r/2).astype('f')
        q=(t.astype(float)@uv-off)/r
        lo=np.floor(q.min(axis=1)-.05/r).clip(0,dim)
        hi=(np.floor(q.max(axis=1)+.05/r)+1).clip(0,dim)
        print('visits',sun,int(np.prod(hi-lo,axis=1).sum()),'bounds',lo.min(axis=0),hi.max(axis=0))
def rays(idx,t,rt,hit,x,y,z,ground=False):
    # Moller-Trumbore against cropped source triangles only
    a,b,c=np.moveaxis(t.astype(float),1,0);e1=b-a;e2=c-a
    dot=lambda a,b:(a*b).sum(axis=-1)
    for sun in ([.63,.92,.42],[-.46,.162,-1.]):
        v=sun/np.linalg.norm(sun);p=np.cross(v,e2);det=dot(e1,p)
        o=np.array([x,y,z])-v*((y-22.12)/v[1] if ground else 5);w=o-a;q=np.cross(w,e1)
        with np.errstate(invalid='ignore',divide='ignore'):
            u=dot(w,p)/det;v2=dot(v,q)/det;dist=dot(e2,q)/det
        m=rt&(u>0)&(v2>0)&(u+v2<1)&(dist>.58)&(dist<1150)
        print('ray',sun,'origin',o,'hits',sorted((round(float(dist[j]),4),int(idx[j]),bool(hit[j])) for j in np.where(m)[0])[:8])
if __name__=='__main__':
    s,sc,*e=fused();inspect('E',s,sc,*e,3419.5,-3685.7)
    s,*a=district()
    for label,x,z in [('D',1656.8,-2813.),('candidate',1822.3,-2633.64)]:
        hit,rt,_=inspect(label,s,s[:0],*a,x,z)
        idx,t,d,k=a
        projection(t[hit&rt])
        # choose a high triangle with a large projected area
        area=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)
        q=np.where(hit&rt,area*(t[:,:,1].mean(axis=1)-22)**2,0).argmax()
        print('target',idx[q],t[q].tolist())
        rays(idx,t,rt,hit,*t[q].mean(axis=0))
        rays(idx,t,rt,hit,*t[q].mean(axis=0),ground=True)
