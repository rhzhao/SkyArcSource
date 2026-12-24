# Port of weather.rs for a level pass at 200 m/s. Old puffs in column() use drift = wind_now * t*(.45+.48*t/48).
from math import *
def sm(a,b,x):
    u=min(max((x-a)/(b-a),0),1);return u*u*(3-2*u)
def gu(t,s): return .5-.5*cos(tau*t/s) if 0<=t<s else 0
def wind(level,t,x,y,z,h):
    b=min(level,1);st=max(level-1,0);sh=(min(h,220)/10)**.14*(1-.26*sm(2400,8500,y));la=1-sm(1000,5500,h)
    p=gu((t+x*.0009)%21,6.5)-.55*gu((t+9+z*.0002)%21,5);g=la*(.35*b+1.35*st)
    e=.48*sin(.63*t+.0061*z)+.29*sin(.009*x-.012*z+1.09*t)+.23*sin(1.84*t-.023*x+.021*z)
    return (sh*(1.1*b+1.28*st+g*(p+e*.72)),sm(0,14,h)*g*(e+.3*p),sh*(3.85*b+3.6*st+g*(1.35*p-e)))
for level in(1,2):
    for h in(300,2000):
        w=[wind(level,i/60,1200,h,7000-200*i/60,h) for i in range(60*60)]
        for age in(24,40):
            k=age*(.45+.48*age/48)
            off=[(a[0]*k,a[2]*k) for a in w]
            one=max(dist(off[i],off[i+60]) for i in range(len(off)-60))
            span=max(o[1] for o in off)-min(o[1] for o in off)
            print('weather',level,'height',h,'puff age',age,'max shift in 1 s',round(one,1),'m, range along z in 60 s',round(span,1),'m')
