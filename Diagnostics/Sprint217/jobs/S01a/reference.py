"""Synthetic wall_finish at p=0, n=+Z, colour=1, FP32 with ideal bilinear interpolation."""
import struct
def f(x): return struct.unpack('f',struct.pack('f',x))[0]
def add(a,b):return f(f(a)+f(b))
def mul(a,b):return f(f(a)*f(b))
def div(a,b):return f(f(a)/f(b))
def fade(a,b,x):
    t=min(1,max(0,div(add(x,-a),add(b,-a))))
    return add(1,-mul(mul(t,t),add(3,-mul(2,t))))
rng=723899
seed=[]
for _ in range(258):
    rng=(rng*1664525+1013904223)&0xffffffff
    seed.append(div(rng>>24,255))
def mix(a,b,t):return add(mul(a,add(1,-t)),mul(b,t))
v=f(.23)
t=add(add(mul(mul(v,v),add(3,-mul(2,v))),.5),-.5)
vein=mix(mix(*seed[:2],t),mix(*seed[256:],t),t)
wear=grain=seed[0]
print('tag,fp,clarity,joint,finish,forced_zero')
for tag,h in [(38,.68),(39,1.65),(40,.132),(41,1.21),(64,1.65),(39.125,.68)]:
    w=.008 if tag==40 else .019
    for fp in [.01,.125,.6,1.,2.]:
        clarity=fade(.23,.98,div(fp,h))
        r=max(f(.012),mul(fp,.5))
        joint=mul(clarity,mul(fade(add(w,-r),add(w,r),0),min(1,div(w,r))))
        fine=add(mul(.31,add(vein,-.5)),mul(.084,add(grain,-.5)))
        coarse=mul(.12,add(wear,-.5))
        variation=add(add(1,mul(fine,clarity)),coarse)
        result=add(variation,mul(.44 if tag==40 else -.39,joint))
        if clarity==0: assert result==add(1,coarse)
        print(tag,fp,clarity,joint,result,add(1,coarse),sep=',')
