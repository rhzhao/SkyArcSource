"""Arithmetic models of isolated expressions. Values are synthetic, never captured pixels."""
from pathlib import Path
from struct import pack,unpack
from math import asin,degrees
def f(x):return unpack('f',pack('f',x))[0]
def h(x):return unpack('e',pack('e',x))[0]
def smooth(a,b,x):
    t=min(max((x-a)/(b-a),0),1)
    return t*t*(3-2*t)
print('MixBelow angle',degrees(asin(-.04)), 'blends',[(y,smooth(-.04,.06,y)) for y in [-.04,-.02,-.01,0.]])
print('Mirror: flat bed, pane height 10, ray.y=-.05, ridge=',max(-10./d for d in (420,2250,6380)),'slope=',-.05/(1-.05**2)**.5)
print('RT miss/hit: example with reflected weight=.6 and red=.7, d=1000',.042+(.7-.042)*.6)
print('Reef route conservative separation in z',21584-65-(6730+36),'m')
print('M2 daytime, framed, normal incidence, tint.r=.14, sun.w=1, light=0, twilight=exposure=spec=0, FP32 vs FP16 inputs')
t=f(.14); tint=f(f(t*f(f(.28)+f(.23)))+f(.009)); c=f(.055)
w=f(f(.25)+f(f(f(.965)-f(.25))*c))
base=f(tint*f(.5))
glow=0.0
print('weight',w,'back',tint,'glow',glow)
for r in [.4999,.5001,40000.]:
    y=f(base+f(f(f(r)-base)*w))
    print('env.r',f(r),'after clamp+half',h(min(f(r),32768.)),'base FP32',y,'final FP32',f(y+glow))
print('clamp alone, rho=1, w=.289325, incoming R=40000.0, high minus clamped before rounding',w*(40000-32768))
radius=max(.012,.01/(2*2.55));joint=.009
mul=(1-smooth(.009-radius,.009+radius,joint))*min(1,.009/radius)
mt=f(f(.67)*f(mul))
v=f(.8)
exact=f(v+f(f(f(.024)-v)*mt))
m2=f(v+h(h(h(.024)-h(v))*h(mt)))
print('mullion scalar input, mul, fp32 mix weight, output high, output mixed, difference',v,mul,mt,exact,m2,m2-exact)
print('Grid edge, CPU arithmetic model, round to nearest even')
z=f(24575.998046875)
tile=f(f(z+24576)/64)
print(z,abs(z)<24576,f(z+24576),tile,'X=0 header',int(tile)*768+384,'header_count',768*768)
P=Path(__file__).resolve().parents[2]/'stock/proof'
for n in ['hardware','daylight','clear_dusk','nocturnal','night']:
    s=(P/'AA'/(n+'.metal')).read_text()
    for name in ['town_sun','lamp_irradiance','street_contact']:
        start=s.index(' '+name+'(\n')
        fn=s[start:s.index('\n}',start)]
        assert fn.count('24576.0')==2 and '768u * ' in fn and 'metal::float2(64.0)' in fn
        print(n,name,s.count('\n',0,start)+1)
print('Models only. No Metal execution or image output.')
n=16_777_220
print('Hypothetical vehicle triangle count and last exact index',n,n-1,'last converted FP32 index',f(n-1),'paint access',18+int(f(n-1)),'paint size',n+18)
