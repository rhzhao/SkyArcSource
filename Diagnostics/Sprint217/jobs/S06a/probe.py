"""Synthetic checkpoints of frozen graphics/shaders/scene.wgsl. No texture or GPU execution."""
from struct import pack,unpack
def f(x):return unpack('f',pack('f',x))[0]
def m(a,b):return f(f(a)*f(b))
def a(x,y):return f(f(x)+f(y))
def inv(x):return a(1,-x)
def s(lo,hi,x):
    t=max(0,min(1,f(a(x,-lo)/a(hi,-lo))))
    return m(m(t,t),a(3,-m(2,t)))
def mix(x,y,t):return a(m(x,inv(t)),m(y,t))
def row(*r):print('| '+' | '.join(format(x,'.9g') if type(x)==float else str(x) for x in r)+' |')
row('检查点','输入','权重','红通道结果','故意错算')
print('|---|---|---:|---:|---:|')
C=f(.25)
for y,d in [(0,739.99),(0,740),(2,1000),(2.48,1000),(-2.5,1000)]:
    t=m(inv(s(1,2.48,y)),s(-2.5,0,y)) # both noises zero
    base=m(C,inv(m(.47,t)))
    # for near case dune=0 flecks=.5 salt=0 ridgelet=0. fade rounds out.
    near=f(y)<f(5.9) and f(d)<740
    b=inv(s(1.9,5.9,y))
    out=a(m(base,a(1,m(m(b,m(.14,-.5)),inv(s(430,740,d))))),m(m(.004,b),t)) if near else base
    row('潮线794',f'y={y} d={d}',t,out,base if near else C)
for y in [5.9,6.8,6.801]:
    w=inv(s(3,5.85,a(a(y,m(1.33,-.5)),m(.64,-.5)))) if f(y)<=f(6.8) else 0
    row('台地80',f'y={y}',w,mix(C,m(.74,.77),w),C)
for dy in [0,6,6.8,6.81]:
    h=a(a(738,dy),-738)
    rim=m(m(s(-1,.3,h),inv(s(.75,6.8,h))),.88)
    def rim_color(salt):return mix(C,m(mix(.14,.32,salt),a(.55,m(.45,s(.2,2.1,h)))),rim)
    row('湖砾780',f'h={h}',rim,rim_color(1),rim_color(0))
for y in [1.9,2,3.5]:
    mask=s(1.3,3.5,y)
    lawn=m(m(.52,mask),.93)
    def garden(straw):return mix(C,m(.029,a(.66,m(.72,straw))),lawn)
    def cement(mulch):return mix(garden(1),m(.272,a(.73,m(.32,mulch))),mask)
    row('庭草810',f'y={y}',lawn,garden(1),garden(0))
    row('水泥817',f'y={y}',mask,cement(1),cement(0))
for fp in [.18,.8,2.2]:
    def turf(straw,rake,mulch):
        wear=s(.43,.8,a(a(m(.41,.5),m(.35,straw)),m(.24,.5)))
        v=mix(C,mix(.041,.252,wear),.42)
        k=a(a(m(.34,a(straw,-.5)),m(m(.23,a(rake,-.5)),inv(s(.6,2.2,fp)))),m(m(.24,a(mulch,-.5)),inv(s(.18,.8,fp))))
        return m(v,a(1,k))
    for i,label in enumerate(['straw','rake','mulch']):
        z=[1,1,1];z[i]=0
        row('草地806',f'fp={fp} 缺{label}',1,turf(1,1,1),turf(*z))
