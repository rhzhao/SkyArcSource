"""E2: are the 96 real '31' triangles visible from any of the 690 archived eyes? Direct segments eye->point against page-19 triangles, plus a coarse all-direction test. Opaque pass has cull None, so both sides block."""
import csv, json, numpy as np
np.seterr(all='ignore')   # Accelerate raises spurious matmul flags
from pathlib import Path
E=Path(__file__).resolve().parent; Z=np.load(E/'tmp/p19.npz'); T=Z['tri'].astype(np.float64); M=Z['mat']
S=T[M==31]; c=S.reshape(-1,3).mean(0); assert len(S)==96
near=T[(M!=31)&(np.abs(T.mean(1)[:,[0,2]]-c[[0,2]])<[60,40]).all(1)&(np.abs(T.mean(1)[:,1]-c[1])<40)]
eyes=np.array([list(map(float,r[6:9])) for r in csv.reader(open('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/poses.csv'))])
bary=np.array([[1,1,1],[4,1,1],[1,4,1],[1,1,4],[10,1,1],[1,10,1],[1,1,10],[8,8,1],[1,8,8],[8,1,8]],float); bary/=bary.sum(1,keepdims=True)
pts=np.einsum('bk,tkx->tbx',bary,S).reshape(-1,3)
def blocked(o,d,limit):         # any near triangle hit at 1e-4 m < t < limit; o (3), d (n,3)
    done=np.zeros(len(d),bool); e1=near[:,1]-near[:,0]; e2=near[:,2]-near[:,0]; s=o-near[:,0]
    sel=(np.abs(near.mean(1)-o)[:,[0,2]]<24).all(1); e1,e2,s=e1[sel],e2[sel],s[sel]; q=np.cross(s,e1); w=(e2*q).sum(1)
    for i in range(0,len(e1),256):
        a,b,u,v,ww=e1[i:i+256],e2[i:i+256],s[i:i+256],q[i:i+256],w[i:i+256]; j=np.flatnonzero(~done)
        if not len(j): break
        n=np.cross(a,b); det=-(d[j]@n.T); r=1/np.where(det==0,np.nan,det)
        h=d[j][:,None,:]; p=np.cross(h,b[None]); B=(p*u[None]).sum(2)*r; C=(d[j]@v.T)*r; t=ww[None]*r
        done[j]|=((B>=0)&(C>=0)&(B+C<=1)&(t>1e-4)&(t<(limit[j] if np.ndim(limit) else limit))).any(1)
    return done
from multiprocessing import get_context
def job(o):
    v=eyes-o; L=np.linalg.norm(v,axis=1); a=blocked(o,v/L[:,None],L[:,None]); i=np.arange(512)+.5; y=i/512; r=np.sqrt(1-y*y); g=i*np.pi*(3-5**.5)
    b=blocked(o,np.c_[r*np.cos(g),y,r*np.sin(g)],1e9); return int((~a).sum()),int((~b).sum()),float(y[~b].max()) if (~b).any() else 0.
if __name__=='__main__':
    with get_context('fork').Pool(4) as p: R=np.array(p.map(job,pts,8))
    out=dict(triangles=96,points=len(pts),eyes=len(eyes),eye_segments=len(pts)*len(eyes),open_eye_segments=int(R[:,0].sum()),upper_directions=len(pts)*512,open_upper=int(R[:,1].sum()),open_points=int((R[:,1]>0).sum()),open_upper_max_elevation_sine=float(R[:,2].max()),eye_min_height_above=float(eyes[:,1].min()-c[1]),near_triangles=len(near),y_31=[float(S[:,:,1].min()),float(S[:,:,1].max())])
    (E/'sight31.json').write_text(json.dumps(out,indent=1)); print(out)
