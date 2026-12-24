"""X1: delayed attribute evaluation via a per-pixel visibility record.

Only the standalone CPU diagnostic is executable. No Metal, hardware RT or GPU
execution is implied. Normal CLI path defaults to the frozen CPU proxy.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import numpy as np
import fixture as f

F = np.float32
U = np.uint32
I = np.int32
P = f.W*f.H
FORMATS = ('X1','bc2','half','flat','quad','strict','affine','floatgrad','igrad','analytic')

@dataclass(frozen=True)
class Frame:
    # Values are local simulation tickets, never evidence of hardware status.
    scene: int = 1
    ticket: int = 1
    domains: tuple = (1,1,1,1,1)
    view: str = 'main'
    period: str = 'daylight'
    mode: str = 'balanced'
    samples: int = 1
    serial: int = 325
    resources: bool = True
    def coherent(self):
        return self.scene>0 and self.ticket>0 and self.domains==(self.scene,)*5
    def eligible(self):
        return (self.coherent() and self.resources and self.view=='main'
                and self.period=='daylight' and self.mode=='balanced'
                and self.samples==1 and self.serial==325)

@dataclass(frozen=True)
class Capture:
    record: np.ndarray            # H × W × 4 uint32, colour attachment emulation
    depth: np.ndarray             # H × W float32, existing reverse-Z attachment
    passed: int                   # debug count only, not a shader counter
    ticket: Frame

def frozen_input(s):
    """Byte guard over immutable X fixture v1. Out-of-scope edits need a new freeze."""
    h=hashlib.sha256()
    for key in sorted(s):
        value=s[key]
        h.update(key.encode())
        h.update(value.dtype.str.encode())
        h.update(str(value.shape).encode())
        h.update(value.tobytes())
    return h.hexdigest()=='7e1982a6f20a048e9d74eebb83051b8c3d8f747cf5ec9e81b2b7216c636fd13c'

def source_ids(s):
    page, first = s['page'],s['first']
    if not (np.all((page[1:]>=1)&(page[1:]<=255)) and
            np.all((first[1:]>=0)&(first[1:]%3==0)&(first[1:]//3<0xffffff))):
        raise ValueError('source ID overflow / misaligned triangle')
    keys=(page.astype(U)<<24)|((first//3).astype(U)+U(1))
    keys[0]=0
    if not np.all(keys[1:]>keys[:-1]):
        raise ValueError('duplicate or unordered source address')
    return keys

def validate(s):
    if tuple(s['crop'])!=(704,640) or tuple(s['origin'])!=(1015.,263.,-2867.):
        raise ValueError('view not in frozen scope')
    if not (np.all((s['tid']>0)&(s['tid']<len(s['page']))) and
            np.all(s['tid'][1:]>=s['tid'][:-1]) and
            np.all((s['x']>=0)&(s['x']<f.W)&(s['y']>=0)&(s['y']<f.H)) and
            np.all((s['z']>0)&(s['z']<=1))):
        raise ValueError('invalid submission or depth')
    if not np.isin(s['tag'][1:],[0,33,40,43,44]).all():
        raise ValueError('unhandled material')
    if not (s['paint'][:,:,3]==s['tag'][:,None]).all():
        raise ValueError('mixed or stale material')
    if not (np.isfinite(s['paint']).all() and np.isfinite(s['p']).all()
            and np.isfinite(s['xy']).all() and np.isfinite(s['w']).all()
            and (s['w'][1:]>=.55).all() and np.isfinite(s['bc']).all()):
        raise ValueError('invalid projection')
    return source_ids(s)

def capture(s,frame=Frame(),strict=False):
    """Preserve source order. Only record + depth survive this pass."""
    if not frame.eligible():
        raise ValueError('unsupported frame')
    keys=validate(s)
    data=np.zeros((P,4),U)
    depth=np.zeros(P,F)
    bc=s['bc'].view(U)
    count=0
    for j,(pix,tid,z) in enumerate(zip(s['y']*f.W+s['x'],s['tid'],s['z'])):
        if z<depth[pix] or (strict and z==depth[pix]):
            continue
        depth[pix]=z
        data[pix,0]=keys[tid]
        data[pix,1:]=bc[j]
        count+=1
    data.flags.writeable=False
    depth.flags.writeable=False
    return Capture(data.reshape(f.H,f.W,4),depth.reshape(f.H,f.W),count,frame)

def _perspective(bc,w,value):
    # Deliberately unnormalized q, matching F_cpu's operation order. The
    # different grouping of a dot after normalizing q is not equivalent.
    q=bc/w
    d=q[:,0]+q[:,1]+q[:,2]
    if (d<=0.).any() or not np.isfinite(d).all():
        raise ValueError('helper outside positive perspective domain')
    u=q[:,0,None]*value[:,0]+q[:,1,None]*value[:,1]+q[:,2,None]*value[:,2]
    return u/d[:,None]

def ratio_nearest(edge,area):
    """Control for an integer edge -> binary32 conversion, reproduced in MSL.

    Operands must be < 2^30. Restoring long division with a guard and sticky
    remainder avoids separately rounding both integers prior to division.
    This prioritizes correctness, not speed.
    """
    edge,area=np.broadcast_arrays(edge,area)
    if np.any(area==0) or np.any(np.abs(edge)>=(1<<30)) or np.any(np.abs(area)>=(1<<30)):
        raise ValueError('outside rational control domain')
    zero=edge==0
    sign=((edge<0)^(area<0)).astype(U)<<U(31)
    n=np.maximum(np.abs(edge),1).astype(U)
    d=np.abs(area).astype(U)
    def ilog(v):
        exponent=np.zeros(v.shape,I)
        for shift in (16,8,4,2,1):
            delta=np.where((v>>U(shift))!=0,U(shift),U(0))
            v=v>>delta
            exponent+=delta.astype(I)
        return exponent
    exp=ilog(n)-ilog(d)
    n=n<<np.maximum(-exp,0).astype(U)
    d=d<<np.maximum(exp,0).astype(U)
    adjust=(n<d)
    n=n<<adjust.astype(U)
    exp-=adjust.astype(I)
    rem=n-d
    sig=np.ones(n.shape,U)
    for _ in range(23):
        rem=rem<<U(1)
        bit=(rem>=d).astype(U)
        sig=(sig<<U(1))|bit
        rem-=bit*d
    twice=rem<<U(1)
    sig+=((twice>d)|((twice==d)&((sig&U(1))!=0))).astype(U)
    bits=sign|np.where(zero,U(0),((exp+126).astype(U)<<U(23))+sig)
    return bits.view(F)

def _helpers(xy,x,y,dtype):
    """Independent triangle plane evaluation. No adjacent ID/depth/payload reads."""
    integer_divide = dtype==np.int32
    v=np.rint(xy*256.).astype(dtype)
    a=v[:,[1,2,0]]
    b=v[:,[2,0,1]]
    # Line through opposite vertices, evaluated relative to its first endpoint.
    ax=a[:,:,1]-b[:,:,1]
    ay=b[:,:,0]-a[:,:,0]
    area=ax[:,0]*(v[:,0,0]-a[:,0,0])+ay[:,0]*(v[:,0,1]-a[:,0,1])
    if (area==0).any():
        raise ValueError('degenerate covered triangle')
    def evaluate(sx,sy):
        px=(sx*256+128).astype(dtype)
        py=(sy*256+128).astype(dtype)
        edge=ax*(px[:,None]-a[:,:,0])+ay*(py[:,None]-a[:,:,1])
        if integer_divide:
            return edge.astype(F)/area.astype(F)[:,None]
        if dtype==np.int64:
            return ratio_nearest(edge,area[:,None])
        return (edge/area[:,None]).astype(F)
    return evaluate(x^1,y),evaluate(x,y^1),ax,ay,area

def _analytic(ax,ay,area,w,bc,local,values):
    # Negative control. The local slope of a rational function need not be its
    # finite difference across a 2x2 hardware helper quad.
    def derivative(axis):
        dq=(axis*256./area[:,None]).astype(F)/w
        num=(dq[:,:,None]*(values-local[:,None,:])).sum(1)
        return num/(bc/w).sum(1)[:,None]
    return derivative(ax),derivative(ay)

def resolve(s,cap,kind='X1'):
    if kind not in FORMATS:
        raise ValueError('unknown diagnostic')
    if not cap.ticket.eligible():
        raise ValueError('unsupported capture')
    keys=source_ids(s)
    live=cap.record[:,:,0]!=0
    y,x=np.nonzero(live)
    if not np.all(np.isfinite(cap.depth)) or not np.all((cap.depth>=0.)&(cap.depth<=1.)) or not np.array_equal(live,cap.depth>0):
        raise ValueError('invalid depth/coverage pair')
    stored=cap.record[live]
    tid=np.searchsorted(keys,stored[:,0]).astype(I)
    if (tid>=len(keys)).any() or not np.array_equal(keys[tid],stored[:,0]):
        raise ValueError('orphaned source ID')
    bc=stored[:,1:].copy().view(F)
    if not np.isfinite(bc).all() or (bc<0).any() or (bc>1).any() or (abs(bc.sum(1)-1.)>2.e-7).any():
        raise ValueError('invalid barycentric record')
    if kind=='bc2':
        bc[:,2]=1.-bc[:,0]-bc[:,1]
    elif kind=='half':
        bc=bc.astype(np.float16).astype(F)
    w=s['w'][tid]
    value=s['p'][tid]-s['eye']
    if kind=='affine':
        w=np.ones_like(w)
    local=_perspective(bc,w,value)
    paint=_perspective(bc,w,s['paint'][tid])
    if kind=='flat':
        paint[:,3]=s['tag'][tid]
    bx,by,ax,ay,area=_helpers(s['xy'][tid],x,y,F if kind=='floatgrad' else (I if kind=='igrad' else np.int64))
    if kind=='quad':
        # Negative control. Reading another primitive's visible payload.
        tmp=np.zeros((f.H,f.W,3),F)
        tmp[live]=local
        across=tmp[y,x^1]
        down=tmp[y^1,x]
    else:
        across=_perspective(bx,w,value)
        down=_perspective(by,w,value)
    dx=(across-local)*np.where(x%2==0,F(1.),F(-1.))[:,None]
    dy=(down-local)*np.where(y%2==0,F(1.),F(-1.))[:,None]
    if kind=='analytic':
        dx,dy=_analytic(ax,ay,area,w,bc,local,value)
    attrs=f.derived(local,dx,dy,paint,tid,s['tag'][tid],cap.depth[live],s['eye']+s['origin'])
    if not all(np.isfinite(v).all() for v in attrs.values()):
        raise ValueError('invalid reconstructed attributes')
    out=dict(rgba=f.canvas())
    out['rgba'][live]=f.shade(attrs)
    for k in ('id','depth','tag','raw','branch'):
        out[k]=np.zeros((f.H,f.W),attrs[k].dtype)
        out[k][live]=attrs[k]
    return out,attrs

def render(s,enabled=False,frame=Frame(),current=None):
    """Only the supported mode can enter X1, and stale frames cannot publish."""
    if current is None: current=lambda:frame
    if not frozen_input(s):
        return None,'hold:scene-needs-new-freeze'
    if not frame.coherent() or current()!=frame:
        return None,'hold:stale-or-incomplete'
    if not enabled or not frame.eligible():
        out=f.reference(s)
        route='F_cpu:off' if not enabled else 'F_cpu:unsupported'
    else:
        try:
            cap=capture(s,frame)
            if current()!=cap.ticket:
                return None,'hold:stale-capture'
            out,_=resolve(s,cap)
            route='X1_cpu'
        except ValueError as err:
            # The supplied canonical F input must itself be valid. A bad scene
            # is held by the caller; only unsupported candidate metadata falls back.
            out=f.reference(s)
            route='F_cpu:'+str(err)
    if current()!=frame:
        return None,'hold:stale-publish'
    return out,route

if __name__=='__main__':
    p=argparse.ArgumentParser()
    switch=p.add_mutually_exclusive_group()
    switch.add_argument('--x1',action='store_true',help='enable off-line CPU visibility-buffer experiment')
    switch.add_argument('--no-x1',action='store_true',help='explicitly keep F_cpu (default)')
    args=p.parse_args()
    out,route=render(f.load(),enabled=args.x1)
    if out is None:
        raise RuntimeError(route)
    print(json.dumps(dict(route=route,covered=int((out['id']!=0).sum()),
                          sha256=hashlib.sha256(out['rgba'].tobytes()).hexdigest())))
