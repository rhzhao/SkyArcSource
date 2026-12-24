"""Reference rays against the actual triangles, and clear approaches to sample buildings."""
import sys;sys.path.insert(0,'graphics/tools/kovik');sys.argv=['x','../base']
import registry237 as R, numpy as np, io, contextlib
with contextlib.redirect_stdout(io.StringIO()): old,live,keys,ids,shapes,out,cells,blob=R.measure()
T=[];W=[]
for n,f in R.PACKS:
    p=R.Pack(n,f); own=np.zeros(len(p.n),np.int32)
    for k in live:
        if k[:2]==n: own[out[k]['faces']]=ids[k]
    s=~((p.mat>=24)&(p.mat<=27)); q=s&(p.n==4)
    T+= [p.p[s][:,:3],p.p[q][:,[0,2,3]]];W+=[own[s],own[q]]
T=np.concatenate(T);W=np.concatenate(W);C=T.mean(1);S=np.sqrt(((T-C[:,None])**2).sum(2).max(1))
def shoot(a,b,only=True):
    d=b-a;L=np.linalg.norm(d);u=(d/L).astype('f4');r=C-a.astype('f4');s=r@u
    k=np.flatnonzero(((r*r).sum(1)-s*s<=(S+.01)**2)&(s>-S)&(s<L+S))
    if only:k=k[W[k]>0]
    t=T[k].astype(float);e,f=t[:,1]-t[:,0],t[:,2]-t[:,0];h=np.cross(d,f);det=(e*h).sum(1);ok=np.abs(det)>1e-9
    k,t,e,f,h,det=k[ok],t[ok],e[ok],f[ok],h[ok],det[ok];g=a-t[:,0];U=(g*h).sum(1)/det;q=np.cross(g,e);V=(q@d)/det;Q=(f*q).sum(1)/det
    ok=(U>=-1e-6)&(V>=-1e-6)&(U+V<=1+1e-6)&(Q>=0)&(Q<=1)
    if not ok.any():return 0,1.
    j=np.argmin(np.where(ok,Q,9));return int(W[k[j]]),float(Q[j])
if __name__=='__main__':
    rng=np.random.default_rng(237);lk=list(live);rows=[]
    by={n:[k for k in lk if k[:2]==n] for n in('01','02','03','04','05','06','07')}
    for i in range(280):
        k=rng.choice(by[list(by)[i%7]]);b=out[k]
        p=np.array([b['center'][0],b['base']+b['body']*rng.uniform(.3,.8),b['center'][1]])
        az=rng.uniform(0,2*np.pi);el=np.radians(rng.uniform(3,45));dist=rng.uniform(150,900)
        v=np.array([np.cos(az)*np.cos(el),np.sin(el),np.sin(az)*np.cos(el)])
        a,e=np.round(p+v*dist,3),np.round(p-v*rng.uniform(0,60),3)
        w,t=shoot(a,e);rows.append([*a,*e,w,round(t,6)])
    with open('crates/sky-world/src/battle/registry/rays.csv','w') as f:
        f.write('ax,ay,az,bx,by,bz,id,t\n');[f.write(','.join(map(str,r))+'\n') for r in rows]
    print(len(rows),'rays, misses',sum(r[6]==0 for r in rows))
    # Free lines of fire at 10 degrees from 1200 m, nothing drawn in between.
    want=[k for k in lk if live[k]['use'] in('工坊','湖畔公寓','滨湖酒店')]
    for k in want:
        b=out[k];p=np.array([b['center'][0],b['base']+.55*b['body'],b['center'][1]]);good=[]
        for deg in range(0,360,30):
            v=np.array([np.sin(np.radians(deg))*.985,.174,-np.cos(np.radians(deg))*.985])
            if shoot(p+v*1200,p,False)[0]==ids[k]:good.append(deg)
        print(ids[k],k,live[k]['use'],live[k]['family'],b['center'].round(1),'base',round(b['base'],1),'half',b['half'].round(1),'body',round(b['body'],1),'faces',len(b['faces']),'clear from',good)
