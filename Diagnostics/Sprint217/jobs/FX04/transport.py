"""Separate brute force path evaluator and conservative interval classifier."""
from math import sqrt
from typing import NamedTuple
from fixture import H, TAPS, N, LIGHTS, SOURCES

FULL, OPEN, BLOCK, OUT = 'query','empty','inner','outside'
# Outward guard only for these synthetic, well-conditioned domains.
EPS = 1.e-7
def overlap(a,b,c,d):
    return b+EPS >= c and a-EPS <= d

def interval(r,l,x):
    # Projection onto one slab. Enclose the continuous, filtered patch AND all
    # emitter positions. Sign of dx can be negative. Return path length interval.
    dx = x-r.x
    if l.name=='sun':
        if dx*l.x<=0:
            return None
        dy = dx*l.y/l.x
        dz = dx*l.z/l.x
        width = abs(dx)*l.radius
        near = sqrt(dx*dx+dy*dy+max(0,abs(dz)-width)**2)
        far = sqrt(dx*dx+dy*dy+(abs(dz)+width)**2)
        if near>l.reach+EPS or far<.58-EPS:
            return None
        return r.y+.12+dy,H,r.z+dz,H+width,near,far
    t = dx/(l.x-r.x)
    if t<=0 or t>=1:
        return None
    return (r.y*(1-t)+t*l.y,H*(1-t),r.z*(1-t)+t*l.z,
            H*(1-t)+t*l.radius,0,0)

def touched(r,l,p):
    box = interval(r,l,p.x)
    if box is None:
        return False
    y,h,z,w,_,_ = box
    return overlap(y-h,y+h,p.y0,p.y1) and overlap(z-w,z+w,p.z0,p.z1)

def classify(r,l,panels):
    # No approximation for unknown materials, two-sided shading, thin leaves,
    # observer fade, partial coverage, or any potentially transmitting panel.
    if r.kind in ('unknown','thin','double') or r.eye>=2250:
        return FULL
    if l.name!='sun':
        dx = l.x-r.x
        dy = max(0,abs(l.y-r.y)-H)
        dz = max(0,abs(l.z-r.z)-H-l.radius)
        if dx*dx+dy*dy+dz*dz>l.reach**2+EPS:
            return OUT
        if l.cone and (-l.cone*dx<0 or 4*(dy*dy+dz*dz)>dx*dx+EPS):
            return OUT
    maybe = certain = False
    for p in panels:
        if p.name=='ridge' or not touched(r,l,p):
            continue
        maybe = True
        if p.tau:
            return FULL
        y,h,z,w,near,far = interval(r,l,p.x)
        if (p.y0+EPS < y-h and y+h < p.y1-EPS and
            p.z0+EPS < z-w and z+w < p.z1-EPS and
            (l.name!='sun' or (.58+EPS<near and far<966-EPS))):
            certain = True
    return BLOCK if certain else FULL if maybe else OPEN

def smooth(a,b,x):
    f = min(1,max(0,(x-a)/(b-a)))
    return f*f*(3-2*f)

# Reference traverses every panel with a scalar ray. It never asks the
# classifier, never uses its tiles, and never reads a table or previous frame.
def trace(panels,x,y,z,sy,sz,dx,norm,sun,eye):
    near = 1150.
    tau = 1.
    for p in panels:
        if p.name=='ridge':
            continue
        du = p.x-x
        if sun:
            if du*dx<=0 or not .58<=abs(du)*norm<=1150:
                continue
        elif not 0 < du/dx < 1:
            continue
        if p.y0<=y+du*sy<=p.y1 and p.z0<=z+du*sz<=p.z1:
            if not p.tau and sun:
                near = min(near,abs(du)*norm)
            else:
                tau *= p.tau
    if sun:
        return tau*(1-.94*(1-smooth(966,1150,near))*(1-smooth(2250,3250,eye)))
    return tau

class Group(NamedTuple):
    samples: tuple        # pre-accumulation direct contributions
    visibility: tuple     # includes residual used by downstream ambient
    emitted: int          # actual logical shadow tests, excluding support rejects
    terrain: int          # separate terrain evaluations
    method: str

ZERO = (0.,)*N
def evaluate(s,r,l,panels,method):
    if not l.power or method==OUT:
        return Group(ZERO,ZERO,0,0,'off' if not l.power else OUT)
    hits = relief = 0
    sun = l.name=='sun'
    hill = panels[0]
    gain = {'back':0.,'thin':.23,'double':.65}.get(r.kind,1.) if sun else 1.
    samples,vis = [],[]
    for oy,oz,tap in TAPS:
        y,z = r.y+oy,r.z+oz
        energy = s.weather*l.power
        if sun:
            y += .12
            dx = l.x
            sy,sz = l.y/dx,l.z/dx+tap*l.radius
            norm = sqrt(1+sy*sy+sz*sz)
        else:
            dx,dy,dz = l.x-r.x,l.y-y,l.z+tap*l.radius-z
            d2 = dx*dx+dy*dy+dz*dz
            if d2>l.reach*l.reach or (l.cone and (-dx*l.cone<=0 or 4*(dy*dy+dz*dz)>dx*dx)):
                samples.append(0.)
                vis.append(0.)
                continue
            energy *= (1-d2/(l.reach*l.reach))**2/(1+d2*.03)
            sy,sz,norm = dy/dx,dz/dx,0
        if method==FULL:
            v = trace(panels,r.x,y,z,sy,sz,dx,norm,sun,r.eye)
            hits += 1
        elif method==BLOCK:
            v = 1-.94 if sun else 0.
        elif method==OPEN:
            v = 1.
        else:
            raise ValueError(method)
        # Ridge is independent of town_sun. Never bake its product into proof.
        if sun and v>.04 and gain>0:
            relief += 1
            u = hill.x-r.x
            if u*dx>0 and 16<=abs(u)*norm<=12741 and hill.y0<=y+u*sy<=hill.y1 and hill.z0<=z+u*sz<=hill.z1:
                v *= 1-.97
        samples.append(energy*gain*v)
        vis.append(v)
    return Group(tuple(samples),tuple(vis),hits,relief,method)

class Path(NamedTuple):
    base: float
    bounce: float
    reflection: float

# A one-bounce diffuse link and separate specular links. Ray hits resolve
# a surface probe whose actual incident light feeds each propagated channel.
# No light mixing or clamping until every component has been checked.
def target(r,panels,slope):
    for p in panels:
        if p.name=='tower' and p.y0<=r.y<=p.y1 and p.z0<=r.z+slope*p.x<=p.z1:
            return 'tower'
    return 'background'

def transport(s,recs,panels,groups):
    base,links,paths = {},{},{}
    for r in recs:
        rho = s.tint if r.name=='tower' else .35 if r.name=='background' else .62
        sky = {'Day':1.,'Dusk':.44,'Sunset':.16,'Night':.07}[s.period]
        for name in LIGHTS:
            base[r.name,name] = rho*sum(groups[r.name,name].samples)/N
        a = sum(groups[r.name,'sun'].visibility)/N
        base[r.name,'sky'] = rho*(sky*s.weather+s.sky_flash)*(.74+.26*a)
        base[r.name,'emission'] = (s.plume if r.name=='background' else
                                  .28 if r.name=='tower' and s.period=='Night' else 0.)
    for r in recs:
        diffuse = target(r,panels,0) if r.name in ('street','wet','backwall','glass','water') else None
        mirror = (target(r,panels,.03) if r.kind=='glass' else
                  target(r,panels,s.wave) if r.kind=='water' else None)
        links[r.name] = (diffuse,mirror)
        for name in SOURCES:
            bounce = (base[diffuse,name]*(.16 if diffuse=='tower' else .042) if diffuse else 0.)
            spec = base[mirror,name]*(.68 if r.kind=='glass' else .46) if mirror else 0.
            paths[r.name,name] = Path(base[r.name,name],bounce,spec)
    return links,paths
