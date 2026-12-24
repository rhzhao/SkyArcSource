"""Frozen 216 scalar checkpoints. No shader execution or frame claims."""
from pathlib import Path
import struct,math,re,hashlib,json
D=Path(__file__).resolve().parents[2]
paths=[D/'frozen/graphics/shaders'/p for p in ('scene.wgsl','waves.wgsl','common.wgsl')]+sorted((D/'baseline').glob('*.metal'))
ms=(D/'baseline/hardware.metal').read_text()
assert len(paths)==10
src=paths[0].read_text()
assert all(x in src for x in ['lookup+smudge','lookup-smudge','.61*glint','1.-smoothstep(2350.,3900.,dist)'])
def f(x):return struct.unpack('f',struct.pack('f',float(x)))[0]
def add(x,y):return f(f(x)+f(y))
def mul(x,y):return f(f(x)*f(y))
def sin(x):return f(math.sin(f(x)))
def cos(x):return f(math.cos(f(x)))
def sq(x):return mul(x,x)
def dot(x,y):
    a=0.
    for b,c in zip(x,y):a=add(a,mul(b,c))
    return a
packets=[[list(map(f,group.split(', '))) for group in re.findall(r'metal::float4\(([^)]+)\)',s)] for s in ms.splitlines() if '= packet(p_67,' in s]
assert len(packets)==2 and all(len(p)==4 for p in packets)
def sample(x,z,t):
    u=add(dot((x,z),(.009,-.018)),mul(.114,t))
    v=add(dot((x,z),(.029,.013)),-mul(.193,t))
    p=add(x,add(mul(7.2,sin(u)),mul(2.3,cos(v)))),add(z,add(mul(4.8,sin(v)),-mul(5.3,cos(u))))
    phases=[]; h=[0.]*3
    for amp,kx,kz,phase in packets:
        theta=[add(add(dot((i,j),p),-mul(f(math.sqrt(mul(9.81,f(math.sqrt(add(sq(i),sq(j))))))),t)),offset) for i,j,offset in zip(kx,kz,phase)]
        phases+=theta
        d=[mul(mul(a,cos(k)),add(1,mul(.44,sin(k)))) for a,k in zip(amp,theta)]
        r=[dot(amp,[add(sin(k),mul(.22,add(sq(sin(k)),-.5))) for k in theta]),dot(d,kx),dot(d,kz)]
        h=list(map(add,h,r))
    a=add(mul(mul(7.2,h[1]),cos(u)),mul(mul(5.3,h[2]),sin(u)))
    b=add(mul(mul(4.8,h[2]),cos(v)),-mul(mul(2.3,h[1]),sin(v)))
    wave=[mul(w,2.2432432) for w in (h[0],add(add(h[1],mul(.009,a)),mul(.029,b)),add(add(h[2],-mul(.018,a)),mul(.013,b)))]
    return dict(xzt=[x,z,f(t)],p=p,theta=phases,swell=wave,strong=[mul(q,1.38) for q in wave])
def edge(broad):
    s=add(.0018,mul(.0017,broad))
    bottom=add(.998,s);top=add(.002,-s)
    return dict(broad=broad,dy=s,bottom=bottom,top=top,repeat=[bottom%1,top%1])
edges=[edge(b) for b in (0,.5,1)]
assert edges[0]['bottom']<1<edges[1]['bottom'] and edges[1]['top']<0
print(json.dumps(dict(sha256={str(p.relative_to(D)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},waves=[sample(*args) for args in [(0,0,0),(3690,21584,8),(3690,21584,8+1/30),(-21000,13000,8)]],edges=edges),indent=2))
