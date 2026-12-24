"""Shared, CPU-only F proxy. See api.md for boundaries, identity and omissions."""
from pathlib import Path
import hashlib
import numpy as np

W,H=128,96
F=np.float32
I=np.int32
ROOT=Path(__file__).resolve().parent

def load():
    with np.load(ROOT/'sample.npz',allow_pickle=False) as data:
        s={k:data[k] for k in data.files}
    if len(s['tid'])!=50257 or tuple(s['crop'])!=(704,640):
        raise ValueError('unexpected source')
    return s

def vis(s):
    """Independent depth oracle, clear zero, reverse >= then last submitted."""
    q=s['y']*W+s['x']
    d=np.zeros(W*H,F)
    np.maximum.at(d,q,s['z'])
    ok=s['z']==d[q]
    v=np.full(W*H,-1,np.int64)
    np.maximum.at(v,q[ok],np.flatnonzero(ok))
    return v.reshape(H,W)

def depth_passes(s):
    """Return eligible row indices in submission order under sequential early depth."""
    out=np.zeros(len(s['tid']),bool)
    d=np.zeros(W*H,F)
    for i,(p,z) in enumerate(zip(s['y']*W+s['x'],s['z'])):
        if z>=d[p]:
            out[i]=True
            d[p]=z
    return np.flatnonzero(out)

def branch(raw):
    """F F1 forward predicates and wall sub-branch for the sample's material domain."""
    raw=np.asarray(raw,F)
    rounded=np.rint(raw)
    k=np.where(rounded==64,F(39),raw)
    is_wall=((raw>=38)&(raw<=45))|(rounded==64)
    exact=np.isin(k,np.arange(38,46,dtype=F))
    # 100=generic unstaggered brick, -1=district fallback near a raw identity predicate.
    return np.where(is_wall,np.where(exact,k,100),np.where(raw==33,33,np.where(raw==0,0,-1))).astype(I)

def _cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]

def _bary(s,t,x,y):
    xy=np.rint(s['xy'][t]*256).astype(np.int64)
    pt=np.stack((x.astype(np.int64)*256+128,y.astype(np.int64)*256+128),axis=1)
    edge=xy[:,[1,2,0]]-xy
    e=_cross(edge,pt[:,None,:]-xy)
    area=_cross(edge[:,0],xy[:,2]-xy[:,0])
    return (e[:,[1,2,0]]/area[:,None]).astype(F)

def interpolate(bc,w,values):
    """Forward proxy evaluates sum((bc/w)*attribute)/sum(bc/w) in float32."""
    q=bc/w
    den=(q[:,0]+q[:,1])+q[:,2]
    if (den<=0.).any() or not np.isfinite(den).all():
        raise ValueError('singular perspective interpolation')
    prod=q[:,:,None]*values
    return ((prod[:,0]+prod[:,1])+prod[:,2])/den[:,None]

def derived(local,dx,dy,paint,t,tag,depth,eye_world):
    normal=np.cross(dy,dx)
    mag2=(normal*normal).sum(1)
    normal=normal/np.sqrt(np.maximum(F(1e-18),mag2))[:,None]
    normal=np.where(((normal*local).sum(1)>0)[:,None],-normal,normal)
    fw=np.abs(dx)+np.abs(dy)
    fp=np.maximum(F(.01),np.sqrt((fw*fw).sum(1)))
    raw=paint[:,3]
    return dict(p=local+eye_world,dx=dx,dy=dy,n=normal,base=paint[:,:3],raw=raw,fp=fp,depth=depth,id=t,tag=tag,branch=branch(raw))

def attrs(s,i):
    i=np.asarray(i,np.int64)
    if i.ndim!=1 or (i<0).any() or (i>=len(s['x'])).any():
        raise ValueError('attrs takes valid flat row indices only')
    t=s['tid'][i]
    x,y=s['x'][i],s['y'][i]
    w=s['w'][t]
    bc=s['bc'][i]
    local_v=s['p'][t]-s['eye']
    local=interpolate(bc,w,local_v)
    paint=interpolate(bc,w,s['paint'][t])
    # Never mix a different primitive into fine derivatives, even at a silhouette.
    adjacent_x=x^1
    adjacent_y=y^1
    across=interpolate(_bary(s,t,adjacent_x,y),w,local_v)
    down=interpolate(_bary(s,t,x,adjacent_y),w,local_v)
    dx=(across-local)*np.where(x&1,F(-1),F(1))[:,None]
    dy=(down-local)*np.where(y&1,F(-1),F(1))[:,None]
    return derived(local,dx,dy,paint,t,s['tag'][t],s['z'][i],s['eye']+s['origin'])

def _smooth(a,b,x):
    u=np.clip((x-a)/(b-a),0.,1.)
    return (u*u)*(3.-2.*u)

def _fract(x):
    return x-np.floor(x)

def _noise(u,v):
    # Compact deterministic periodic scalar surrogate. No F texture, mip or RT capture.
    x=np.floor(u)
    y=np.floor(v)
    def at(a,b):
        ix=a.astype(np.int64)&63
        iy=b.astype(np.int64)&63
        return ((ix*73+iy*151+(ix^iy)*37+ix*iy*19)&255).astype(F)/F(255.)
    fu=u-x
    fv=v-y
    a=at(x,y)*(1.-fu)+at(x+1.,y)*fu
    b=at(x,y+1.)*(1.-fu)+at(x+1.,y+1.)*fu
    return a*(1.-fv)+b*fv

def material(a):
    """Reduced wall_finish for tags 40, 43, 44 and fallback, and proxy for 0 / 33."""
    p,n,fp,k,base=a['p'],a['n'],a['fp'],a['branch'],a['base']
    out=base.copy()
    metal=k==33
    out[metal]=base[metal]*.87+np.array([.031,.045,.062],F)
    wall=(k==40)|(k==100)
    wood=(k==43)|(k==44)
    horizontal=np.where(abs(n[:,0])>abs(n[:,2]),p[:,2],p[:,0])
    flat=abs(n[:,1])>.71
    u=np.where(flat,p[:,0],horizontal)
    v=np.where(flat,p[:,2],p[:,1])
    if wall.any():
        brick=k[wall]==40
        sx=np.where(brick,F(.356),F(1.44))
        sy=np.where(brick,F(.132),F(.68))
        yy=v[wall]/sy
        xx=u[wall]/sx+np.where(brick,_fract(np.floor(yy)*.5),F(0.))
        seam=np.minimum((.5-abs(_fract(xx)-.5))*sx,(.5-abs(_fract(yy)-.5))*sy)
        clarity=1.-_smooth(.23,.98,fp[wall]/sy)
        hw=np.where(brick,F(.008),F(.019))
        radius=np.maximum(F(.012),fp[wall]*.5)
        joint=(1.-_smooth(hw-radius,hw+radius,abs(seam)))*np.clip(hw/radius,0.,1.)*clarity
        c=_noise(np.floor(xx)+.23,np.floor(yy)+.23)
        h=_noise(horizontal[wall]*1.31,v[wall]*.078)
        q=_noise(u[wall]*11.,v[wall]*11.)
        variation=(1.+(.31*(c-.5)+.084*(q-.5))*clarity)+.12*(h-.5)
        lime=np.where(brick,F(.44),F(-.39))
        out[wall]=base[wall]*(variation+lime*joint)[:,None]
    if wood.any():
        swap=k[wood]==44
        x=np.where(swap,v[wood],u[wood])
        y=np.where(swap,u[wood],v[wood])
        spacing=np.where(swap,F(.208),F(.169))
        row=x/spacing
        d=abs(_fract(row)-.5)
        fade=1.-_smooth(.17,.87,fp[wood]/spacing)
        gap=_smooth(.405,.495,d)
        bevel=1.-_smooth(.013,.061,abs(d-.376))
        fibre=_noise(x*45.,y*1.73)-.5
        board=_noise(np.floor(row)*7.1,y*.2)-.5
        wear=_noise(x*.94,y*.27)-.5
        out[wood]=base[wood]*((1.+.094*wear)+fade*(.15*board-.36*gap+.124*bevel+.13*fibre))[:,None]
    return out

def light(a,m):
    n=a['n']
    dot=n[:,0]*F(-.36)+n[:,1]*F(.8)+n[:,2]*F(.48)
    rgb=m*(.28+.72*np.clip(dot,0.,1.))[:,None]
    rgba=np.empty((len(m),4),np.uint8)
    rgba[:,:3]=np.rint(np.sqrt(np.clip(rgb,0.,1.))*255.).astype(np.uint8)
    rgba[:,3]=255
    return rgba

def shade(a):
    return light(a,material(a))

def canvas():
    return np.zeros((H,W,4),np.uint8)

def reference(s):
    v=vis(s)
    live=v>=0
    a=attrs(s,v[live])
    out=dict(vis=v,rgba=canvas())
    out['rgba'][live]=shade(a)
    for name in ('id','depth','tag','raw','branch'):
        out[name]=np.zeros((H,W),a[name].dtype)
        out[name][live]=a[name]
    return out

if __name__=='__main__':
    s=load()
    r=reference(s)
    valid=r['vis']>=0
    print('samples',len(s['x']),'sequential',len(depth_passes(s)),'final',int(valid.sum()))
    for k,v in r.items():
        print(k,v.shape,v.dtype,hashlib.sha256(v.tobytes()).hexdigest())
    for k in ('tag','branch'):
        print(k,np.unique(r[k][valid],return_counts=True))
    a=attrs(s,np.arange(len(s['x'])))
    assert np.isfinite(shade(a)).all()
    assert all(np.isfinite(v).all() for v in a.values())
    assert np.array_equal(shade(a)[r['vis'][valid]],r['rgba'][valid])
