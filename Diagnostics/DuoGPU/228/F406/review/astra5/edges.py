"""Host binary32 models. No rendering or measurement."""
from pathlib import Path
import json, math, struct, random, itertools
T=Path(__file__).resolve().parent
def f(x):return struct.unpack('f',struct.pack('f',x))[0]
def bits(x):return struct.unpack('I',struct.pack('f',x))[0]
def unbits(x):return struct.unpack('f',struct.pack('I',x))[0]
def ulp(a,b):return abs(bits(a)-bits(b))
def norm(v):
    ss=f(f(f(v[0]*v[0])+f(v[1]*v[1]))+f(v[2]*v[2]))
    return [f(x*f(1/math.sqrt(ss))) for x in v]
def ss(a,b,x):
    t=min(1,max(0,f(f(f(x)-f(a))/f(f(b)-f(a)))))
    return f(f(t*t)*f(3-f(2*t)))
def mix(a,b,t):return f(f(a)+f(f(f(b)-f(a))*f(t)))
ev={}
for r in (500,1100):
    d=unbits(bits(r)-1)
    w=f(1-ss(f(f(.8)*r),r,d))
    assert d<r and w==0
    ev.setdefault('A3_zero_weight',[]).append({'reach':r,'city_d':d,'weight':w,'F_rgb':f(.23),'A3_rgb':0,'F_mix':mix(.17,.23,w),'A3_mix':mix(.17,0,w)})
for x in [.8,.65,.67,.71,.75,.76,.77,.78,.79]+[i/10000 for i in range(5000,8001)]:
    x=f(x);p4=f(x**4);p23=f(x**23)
    t4=f(f(.166)*p4);t23=f(f(.454)*p23)
    old=f(f(f(t4+t23)+f(f(.81)*f(x**162)))+f(f(1.02)*f(x**920)))
    new=f(t4+t23)
    assert old==new
    alt=f(f(.166)*p4+t23)
    if alt!=old:
        ev['A3_contraction_example']={'x':x,'separate':old,'separate_short':new,'fused_first_term':alt,'ULP':ulp(alt,old)}
        break
assert 'A3_contraction_example' in ev
for v in itertools.product([f(i/100) for i in range(20,90,1)], repeat=3):
    if not .85<=sum(x*x for x in v)<=1:continue
    n=norm(v); nn=norm(n)
    if n[1]>.75 or n[1]<.56:continue
    delta=[ulp(x,y) for x,y in zip(n,nn)]
    if max(delta)>1:
        rockmin=ss(.196,.517,f(1-n[1]))
        assert rockmin>.001
        ev['A4_repeat_normalize']={'raw':v,'A4':n,'F':nn,'ULP':delta,'minimum_rock3':rockmin,'p_y':30}
        break
assert 'A4_repeat_normalize' in ev
for x in [f(i/1000) for i in range(55,160)]:
    # endpoint example inside original urban shade range
    a=f(x);b=f(f(.262)*f(f(.31)+f(f(.61)*f(.7))))
    if mix(a,b,1)!=b:
        ev['A4_urban_mix']={'F_shade':a,'paving':f(.262),'sun':f(.7),'F_mix':mix(a,b,1),'A4_direct':b,'ULP':ulp(mix(a,b,1),b)}
        break
top=unbits(bits(24576)-1)
def cell(x,z,prec):
    q=lambda p: int(prec(prec(p+24576)/64))
    xx,zz=q(x),q(z)
    return {'cell':[xx,zz],'id':xx+768*zz,'flat_guard':xx+768*zz<589824}
ev['B3_upper_grid']=[{'p_xz':[x,z],'F_and_B3_binary32':cell(x,z,f),'B3_selftest_binary64':cell(x,z,float)} for x,z in [(top,0.),(0.,top)]]
def bed(dx,dy,a,b,c,e):
    fsum=f(dx+dy)
    if fsum>1:
        return f(f(e+f(f(c-e)*f(1-dx)))+f(f(b-e)*f(1-dy)))
    return f(f(a+f(f(b-a)*dx))+f(f(c-a)*dy))
def bed3(dx,dy,a,b,c,e):
    upper=f(dx+dy)>1
    origin=e if upper else a
    u,v=(f(1-dx),f(1-dy)) if upper else (dx,dy)
    left,right=(c,b) if upper else (b,c)
    return f(f(origin+f(f(left-origin)*u))+f(f(right-origin)*v))
count=0
rng=random.Random(406)
for i in range(20000):
    dx=f(rng.random()); dy=f(1-dx)
    for n in [-1,0,1]:
        z=unbits(bits(dy)+n)
        h=[f(rng.uniform(-750,3800)) for _ in range(4)]
        assert bits(bed(dx,z,*h))==bits(bed3(dx,z,*h))
        count+=1
ev['C1_binary32_diagonal']={'cases':count,'mismatches':0,'seed':406}
print(json.dumps(ev,indent=2))
(T/'edges.json').write_text(json.dumps(ev,indent=2)+'\n')
