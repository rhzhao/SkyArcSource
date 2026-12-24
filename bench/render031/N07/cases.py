"""N07: scalar witnesses only. No source or device access."""
from math import ceil, floor, sqrt
from struct import pack, unpack

def f32(x):
    return unpack('f', pack('f', x))[0]

def unit(v):
    return tuple(x/sqrt(sum(a*a for a in v)) for x in v)

def cell(x):
    return floor((x+24576)/64)

day=unit((.63,.92,.42))
low=unit((-.46,.162,-1))
px,py,pz=2400.,16.,-2976.
# Model trace.rs::sun_bounds for a single vertical triangle, center hit.
def bound(sun,tri):
    top=max(q[1] for q in tri)+.125
    cells=[]
    for axis in (0,2):
        vals=[q[axis] for q in tri]
        cells.append(range(cell(min(vals)-.125),cell(max(vals)+.125)+1))
    h=0
    for x in cells[0]:
        for z in cells[1]:
            for step in range(19):
                y=top+8-sun[1]*max(0,(step-.5)*64)
                if y<=0: break
                if abs(cell(px)-x+round(step*sun[0]))<=1 and abs(cell(pz)-z+round(step*sun[2]))<=1:
                    h=max(h,min(4095,ceil(y)))
    return h

for sign,w in ((-1,.6),(1,.24)):
    ray=unit((sign*.46,.162,sign))
    z=pz+480*sign
    x=px+221*sign
    tri=((x-15,80,z),(x+15,80,z),(x,113,z))
    t=(z-pz)/ray[2]
    hitx,hity=px+t*ray[0],py+.12+t*ray[1]
    assert 0.58<t<966 and 80<hity<113 and abs(hitx-x)<15*(113-hity)/33
    d,l=bound(day,tri),bound(low,tri)
    packed=d if w>.5 else l
    assert py>=packed-8 and (sign>0 or py<l-8)
    print('hardware town_sun precheck',dict(w=w,tri=tri,hit=(hitx,hity,z),t=t,day=d,dusk=l,selected=packed,returned=1,unpruned=0.06))
# Previous representable f32 below +24576. Cell 768 is outside header.
z=f32(24576-2**-9)
iz=int(f32(z+24576)/64)
assert z<24576 and iz==768
print('header edge',z,iz,'index at x=0',iz*768+384,'header length',768**2)
# A 12-bit height cannot encode a conservative upper bound above 4087m.
assert 4100>=4095-8
# AA any-hit then closest result can be near despite requery.
for hits in ((1000.,12.), (1100.,1000.)):
    assert hits[0]>966
    print('any,other',hits,'SUN07 stage 15, SS07 any_dark',int(min(hits)<=966),'fade',int(966<min(hits)<1150))
# Even perfect complementary coding is not proof of a single unblended source.
def srgb_mix(i,j,inv):
    def linear(k):
        c=(22.5+14*k)/255
        return (((1-c if inv else c)+.055)/1.055)**2.4
    return round(255*(1.055*((linear(i)+linear(j))/2)**(1/2.4)-.055))
def decode(a,b):
    k=round((a-22.5)/14)
    assert k==round((255-b-22.5)/14) and abs(a+b-255)<=3
    assert max(abs(a-22.5-14*k),abs(255-b-22.5-14*k))<=2.5
    return k
a,b=[tuple(srgb_mix(i,j,inv) for i,j in zip((1,3,0),(3,3,0))) for inv in (False,True)]
print('synthetic 50% linear mix (1,3,0)+(3,3,0)',a,b,tuple(map(decode,a,b)))
assert tuple(map(decode,a,b))==(2,3,0)
# Split keeps the original building_eclipse predicate, while off reevaluates it.
vis,town,eclipse=.5, f32(1-f32(.94)),1.
assert vis*town<=.04<vis
print('pre-eclipse vis',vis,'split',vis*town/town,'off',vis*(1-.97*eclipse))
# Saturation witness uses the original dusk angle. Arbitrary high dynamic
# casters are an extension case, not a claim about the stock city heights.
high=((2164.,4164.,-3456.),(2194.,4164.,-3456.),(2179.,4197.,-3456.))
t=(-3456.-pz)/low[2]
hx=px+t*low[0]
hy=4100+.12+t*low[1]
assert 4164<hy<4197 and abs(hx-2179)<15*(4197-hy)/33
assert bound(low,high)==4095 and t<966
print('high caster',high,'t',t,'receiver y',4100,'hit',hx,hy,'height cap',bound(low,high)-8)
# f32 normalised basis model. Round after every op, inverse length times
# vector. An estimate for these directions, not a guarantee of Metal math.
def dot(a,b):
    x,y,z=[f32(u*v) for u,v in zip(a,b)]
    return f32(f32(x+y)+z)
def norm(v):
    r=f32(1/f32(sqrt(dot(v,v))))
    return tuple(f32(x*r) for x in v)
def cross(a,b):
    return tuple(f32(f32(a[i]*b[j])-f32(a[j]*b[i])) for i,j in ((1,2),(2,0),(0,1)))
def dp(a,b):
    return sum(x*y for x,y in zip(a,b))
for vec in ((.63,.92,.42),(-.46,.162,-1)):
    d=norm(tuple(map(f32,vec)))
    u=norm(cross((0,1,0),d))
    v=cross(d,u)
    err=[abs(dp(a,d)-goal)*1150 for a,goal in ((u,0),(v,0),(d,1))]
    print('f32 model',d,'u,v,z drift metres at 1150',err)
