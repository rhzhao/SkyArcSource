"""Sprint217 S01b. FP32 scalar model, p=(0,0,0), n=(0,0,1), colour=.5."""
from struct import pack, unpack
from pathlib import Path
from itertools import product
root=Path(__file__).resolve().parents[2]
for path,fragment in [('shaders/district.wgsl','let clarity=1.-smoothstep(.23,.98,fp/span.y);'),
                      ('src/vapour.rs','rng.wrapping_mul(1664525).wrapping_add(1013904223)'),
                      ('shaders/common.wgsl','textureSampleLevel(noise_tex,repeat_samp')]:
    assert fragment in (root/'frozen/graphics'/path).read_text()
def f(x):return unpack('f',pack('f',x))[0]
def mul(a,b):return f(f(a)*f(b))
def add(a,b):return f(f(a)+f(b))
def div(a,b):return f(f(a)/f(b))
def smooth(a,b,x):
    t=max(0,min(1,div(add(x,-a),add(b,-a))))
    return mul(mul(t,t),add(3,-mul(2,t)))
def mix(a,b,t):return add(mul(a,add(1,-t)),mul(b,t))
rng=723899
seed=[]
for i in range(258):
    rng=(rng*1664525+1013904223)&0xffffffff
    seed.append(div(rng>>24,255))
# q=(0,0), cell=(0,0). Ideal bilinear at explicit level zero.
t=add(add(smooth(0,1,.23),.5),-.5)
vein=mix(mix(seed[0],seed[1],t),mix(seed[256],seed[257],t),t)
wear=grain=seed[0]
def clarity(k,fp):
    return add(1,-smooth(.23,.98,div(fp,{38:.68,39:1.65,40:.132,41:1.21,64:1.65}[k])))
def ref(k,fp,v=vein,g=grain,w=wear):
    c=clarity(k,fp)
    h=f(.008 if k==40 else .019)
    r=max(f(.012),mul(fp,.5))
    line=mul(add(1,-smooth(add(h,-r),add(h,r),0)),min(1,div(h,r)))
    joint=mul(line,c)
    detail=add(mul(.31,add(v,-.5)),mul(.084,add(g,-.5)))
    variation=add(add(1,mul(detail,c)),mul(.12,add(w,-.5)))
    return mul(.5,add(variation,mul(.44 if k==40 else -.39,joint)))
def far(w=wear):return mul(.5,add(1,mul(.12,add(w,-.5))))
print('vein grain wear',vein,grain,wear)
for k in [38,39,40,41,64]:
    print('fp=.14 k',k,'clarity',clarity(k,.14),'ref',ref(k,.14),'forced-far',far())
assert ref(40,.14)==far() and ref(64,.14)!=far() and far()!=.5
count=0
for k,fp,v,g,w in product([38,39,40,41,64],[.01,.14,.5,.67,1.2,1.62,9],[0,.5,1,vein],[0,.5,1,grain],[0,.5,1,wear]):
    if clarity(k,fp)==0:
        assert ref(k,fp,v,g,w)==far(w)
        count+=1
print('zero-weight cases matched',count)
