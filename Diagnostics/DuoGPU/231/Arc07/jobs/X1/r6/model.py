"""MSL-level reference expressions. No assumptions about Metal operation fusion."""
from core import *
from decimal import Decimal,localcontext

def words(v):return tuple(bits(x) for x in v)
def floats(v):return tuple(f(x) for x in v)
def fmt(x):return format(float(x),'.14g')
def vec(x):return ' '.join(map(fmt,x))
def sub(x,y):return tuple(fl(a-b) for a,b in zip(x,y))
def add(x,y):return tuple(fl(a+b) for a,b in zip(x,y))
def scale(x,s):return tuple(fl(a*s) for a in x)
def dot32(x,y):
    a,b,c=(fl(i*j) for i,j in zip(x,y))
    return fl(fl(a+b)+c)
def cross32(x,y):
    return tuple(fl(fl(x[i]*y[j])-fl(x[j]*y[i])) for i,j in ((1,2),(2,0),(0,1)))
def dot(x,y):return sum(i*j for i,j in zip(x,y))
def cross(x,y):
    return (x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
def length(x):return math.sqrt(dot(x,x))
def angle(x,y):
    if x is None or y is None or not length(x) or not length(y):return None
    return math.degrees(math.atan2(length(cross(x,y)),dot(x,y)))
def direction(v):
    if not length(v):return None
    return scale(v,fl(1/math.sqrt(dot32(v,v))))
def ordered(w):
    return (w&0x7fffffff)*(-1 if w&HI else 1)
def ulp(a,b):return abs(ordered(bits(a))-ordered(bits(b)))
def steps(a,b):return max(ulp(x,y) for x,y in zip(a,b))
def distance(a,b):return max(abs(x-y) for x,y in zip(a,b))
def model32(p,u,v):
    # dfdy cross dfdx. Each MSL scalar operation rounded separately,
    # xy then z. rsqrt is rounded once from a binary64 computation.
    d=cross32(v,u)
    norm2=max(fl(1e-18),dot32(d,d))
    n=scale(d,fl(1/math.sqrt(norm2)))
    score=dot32(n,tuple(-a for a in p))
    final=n if score>=0 else tuple(-a for a in n)
    w=tuple(fl(abs(i)+abs(j)) for i,j in zip(u,v))
    fp=max(fl(.01),fl(math.sqrt(dot32(w,w))))
    return d,score,final,fp
def model60(p,u,v):
    # Exact conversion of original binary32 values. Decimal 60 digits.
    with localcontext() as context:
        context.prec=60
        q,x,y=[tuple(Decimal.from_float(i) for i in a) for a in (p,u,v)]
        d=cross(y,x)
        inverse=Decimal(1)/max(Decimal('1e-18'),dot(d,d)).sqrt()
        m=tuple(i*inverse for i in d)
        score=dot(m,tuple(-i for i in q))
        n=m if score>=0 else tuple(-i for i in m)
        width=tuple(abs(i)+abs(j) for i,j in zip(x,y))
        footprint=max(Decimal('0.01'),dot(width,width).sqrt())
        return tuple(map(float,d)),float(score),tuple(map(float,n)),float(footprint)
def glass(p,normal,camera):
    # Hypothetical using N local and returned normal, no measured ray.
    eye,origin=camera
    world=add(p,add(eye,origin))
    e=direction(sub(sub(world,origin),eye))
    if not e:return None
    return sub(e,scale(normal,fl(2*dot32(e,normal))))
def camera(s,g,r):
    a=struct.unpack('<192f',read(fname(g,s,r,'globals')))
    return a[80:83],a[84:87]
def group(cells,k):
    x,y=k%W,k//W
    if y^1>=H:return 'edge'
    q=[cells[v*W+u][0]&GEO for v in (y,y^1) for u in (x,x^1)]
    if not q[0]:return 'zero'
    if len(set(q)-{0})>1:return 'multiple'
    return 'single_partial' if 0 in q else 'single'
def pairvec(cells,k,vertical):
    x,y=k%W,k//W
    companion=((y^1)*W+x if vertical else y*W+(x^1))
    if companion>=P:return 'edge',None
    s=cells[k]
    t=cells[companion]
    if not t[0]:return 'empty',None
    a,b=floats(s[1:4]),floats(t[1:4])
    label='same' if (s[0]&GEO)==(t[0]&GEO) else 'other'
    diff=sub(a,b) if (y if vertical else x)&1 else sub(b,a)
    return label,diff
def output(cells,k,cam):
    sv=cells[k]
    if not sv[0]:return None
    key=sv[0]
    mat=(key>>24)&127
    entered=bool(key&HI)
    p,u,v,n=[floats(sv[i:i+3]) for i in (1,4,7,10)]
    fp=f(sv[13])
    get={}
    get.update(page=(key>>19)&31,tri0=key&TRI,tag=mat,branch=int(entered),paint=fmt(f(sv[14])),
               quad=group(cells,k),n_read=vec(n),norm_len=fmt(length(n)),fp_read=fmt(fp))
    est={}
    calc=[model32(p,u,v),model60(p,u,v)]
    for model,(d,score,nm,fp0) in zip(('f','h'),calc):
        est[model]=nm
        values=dict(
            cross=vec(d) if entered else None,
            score=fmt(score) if entered else None,
            flip=int(score<0) if entered else None,
            n=vec(nm) if entered else None,
            n_bits=hx(words(nm)) if entered else None,
            n_exact=int(words(nm)==words(n)) if entered else None,
            n_equal_components=sum(i==j for i,j in zip(words(nm),words(n))) if entered else None,
            n_max_ulp=steps(nm,n) if entered else None,
            n_max_abs=distance(nm,n) if entered else None,
            n_deg=angle(nm,n) if entered else None,
            fp=fmt(fp0),fp_bits=hex8(bits(fp0)),fp_exact=int(bits(fp0)==bits(fp)),fp_ulp=ulp(fp0,fp),fp_abs=abs(fp0-fp))
        get.update({model+'_'+a:b for a,b in values.items()})
    get['faceforward_read']=int(dot(n,p)<=0) if entered else None
    get['normal_flip_later']=int(fl(53.9)<=f(sv[14])<fl(60.1) and dot32(n,p)>0)
    get['estimates_agree_flip']=int(get['f_flip']==get['h_flip']) if entered else None
    get['estimates_agree_words']=int(words(est['f'])==words(est['h'])) if entered else None
    get['estimates_agree_fp']=int(get['f_fp_bits']==get['h_fp_bits'])
    for axis,(label,e),q in zip(['x','y'],[pairvec(cells,k,False),pairvec(cells,k,True)],[u,v]):
        get[axis+'_pair']=label
        get[axis+'_visible']=hx(words(e)) if e else None
        get[axis+'_exact']=int(words(e)==words(q)) if e else None
        get[axis+'_max_abs']=distance(e,q) if e else None
    e1,e2=[pairvec(cells,k,q)[1] for q in (False,True)]
    pe=model32(p,e1,e2) if e1 and e2 else None
    get['vis_n_exact']=int(words(pe[2])==words(n)) if pe and entered else None
    get['vis_n_deg']=angle(pe[2],n) if pe and entered else None
    get['vis_fp_exact']=int(bits(pe[3])==bits(fp)) if pe else None
    get['vis_fp_abs']=abs(pe[3]-fp) if pe else None
    get['vis_both_exact']=int(get['x_exact'] and get['y_exact']) if pe else None
    ray=glass(p,n,cam) if mat in (32,37,63) else None
    get['glass_model_from_read_n']=hx(words(ray)) if ray else None
    get['glass_model_y']=fmt(ray[1]) if ray else None
    get['glass_model_deg_f']=angle(ray,glass(p,est['f'],cam)) if ray and entered else None
    get['glass_model_deg_vis']=angle(ray,glass(p,pe[2],cam)) if ray and pe and entered else None
    return get
