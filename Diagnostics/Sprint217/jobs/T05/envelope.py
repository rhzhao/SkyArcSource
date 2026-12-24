"""T05 independent CPU reference for one frame. No engine access or IO."""
from math import floor, isfinite
from dataclasses import dataclass

VIEW = (2853, 2007)
DIM = (1427, 1004)
FULL = (0, 0, *DIM)
A = (.382,.222,.153,.091,.041,.037,.026,.018)
KX = (.070,.098,.137,.178,-.066,.240,.169,.045)
KZ = (.032,.027,-.024,.115,.132,.042,-.133,.203)
BROAD = .53 * sum(.5**i for i in range(5))
# Coarse static majorants including coordinate Jacobian
h, k = [sum(a*abs(b) for a,b in zip(A,t))*1.44 for t in (KX,KZ)]
u,v = 7.2*h+5.3*k, 4.8*k+2.3*h
DX,DZ = ((h+.009*u+.029*v)*2.49/1.11,(k+.018*u+.013*v)*2.49/1.11)
assert DX < .41 and DZ < .23 and sum(A)*2.49*1.38 < 3.5
assert .61+.23*BROAD < .847 and .073*(.37+1.47+.45*BROAD)<.169
assert .0018+.0017*BROAD<.0036

@dataclass(frozen=True)
class Proof:
    frame: tuple  # identity, includes all mutable inputs described in report
    patches: tuple # x0,y0,x1,y1 normalized post-clip, conservative dist lower bound
    vp_xz: tuple # main VP rows 0,1 restricted to columns 0,2
    night: bool
    strong: bool
    certified: bool = False
    view: tuple = VIEW
    dim: tuple = DIM

def decay(a,b,d):
    t=max(0.,min(1.,(d-a)/(b-a)))
    return 1.-t*t*(3.-2.*t)

def offset(d,rows,night,strong):
    slope=.33*decay(145,760,d)+.145*decay(16,154,d)
    # Fragment uses Euclidean distance. Vertex uses horizontal distance;
    # fragment-only supported after interpolation weight saturates.
    swell=(1.38 if strong else 1.)*decay(690,1008,d)
    def bound(s):
        return ((s*swell+.055+slope*.847)*(.17+.83*decay(55,690,d))+.169)*(.45+.55*decay(1200,5200,d))*(1.22 if strong else 1.)
    a,b=bound(.41),bound(.23)
    if night:
        return .065*a,.065*b
    x,y=(abs(m)*a+abs(n)*b for m,n in rows)
    # s.local.z is vertex height BEFORE depth damping. Do not use fragment d to shrink it.
    return .079*x,.134*y+.009*3.5

def spans(lo,hi,drift,blur,n):
    clamp=lambda x:max(.002,min(.998,x))
    # L0 samples floor(n*uv-.5) and successor, plus two texels per side.
    first=floor(n*(clamp(lo-drift)-blur)-.5)-2
    end=floor(n*(clamp(hi+drift)+blur)-.5)+4
    if end-first>=n: return [(0,n)]
    start=first%n
    stop=start+end-first
    return [(start,min(stop,n))]+([(0,stop-n)] if stop>n else [])

def envelope(p,frame):
    """Union of half-open texel rectangles. None requests uncropped pass with original target size."""
    if (not p.certified or not frame or p.frame!=frame or p.view!=VIEW or p.dim!=DIM
            or type(p.night)!=bool or type(p.strong)!=bool or not p.patches): return None
    try:
        if len(p.vp_xz)!=2 or any(len(r)!=2 or not all(isfinite(x) and abs(x)<=8 for x in r) for r in p.vp_xz): return None
        out=[]
        for x,y,X,Y,d in p.patches:
            if not (0<=x<=X<=1 and 0<=y<=Y<=1 and 0<=d and isfinite(d)): return None
            a,b=offset(d,p.vp_xz,p.night,p.strong)
            xs=spans(x,X,a,0 if p.night else .0005,DIM[0])
            ys=spans(y,Y,b,0 if p.night else .0036,DIM[1])
            out.extend((l,t,r,s) for l,r in xs for t,s in ys)
        return out or None
    except (ValueError,TypeError,OverflowError):
        return None

if __name__=='__main__':
    from dataclasses import replace
    from itertools import product
    print('amplitude, derivatives, fbm',sum(A)*2.49*1.38, DX,DZ,BROAD)
    p=Proof(('fixture',0),((.42,.58,.55,.67,0),),((1.2,-.6),(-.8,.4)),False,True,True)
    for q in [replace(p,**kw) for kw in [dict(certified=False),dict(frame=('fixture',-1)),dict(patches=()),dict(dim=(1426,1003)),dict(view=(1536,1081)),dict(vp_xz=((1,0),(0,float('nan')))),dict(patches=((0,0,1,1,-1),)),dict(patches=((.5,.4,.2,.8,0),))]]:
        assert envelope(q,p.frame) is None
    print('full fallbacks 8')
    count=0
    for night,strong,d,x,y in product((False,True),(False,True),(0,190,690,1008,5200),(0,.45,1),(0,.63,1)):
        q=replace(p,night=night,strong=strong,patches=((x,y,x,y,d),))
        rects=envelope(q,q.frame)
        a,b=offset(d,q.vp_xz,night,strong)
        for i,j,k in product((-1,0,1),repeat=3):
            uv=[max(.002,min(.998,z))+k*blur for z,blur in zip((x+i*a,y+j*b), (0,0) if night else (.0005,.0018+.0017*BROAD))]
            for s,t in product((0,1),repeat=2):
                u,v=[(floor(z*n-.5)+step)%n for z,n,step in zip(uv,DIM,(s,t))]
                assert any(l<=u<r and top<=v<bot for l,top,r,bot in rects)
                count+=1
    print('synthetic tap texels contained',count)
    q=replace(p,patches=((.5,1,.5,1,5200),))
    print('bottom wrap',envelope(q,q.frame))
    print('example',envelope(p,p.frame))
