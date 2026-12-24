import math,sys;sys.path.insert(0,'.')
from geo import floor,BEA
P=[(-260,-1960,393,178),(100,-2150,392,180),(640,-2380,384,181),(1440,-2905,263,206),(2140,-3200,168,232),(2370,-3470,150,246),(2500,-3720,190,248),(2650,-4080,262,250),(3000,-4850,340,250),(3380,-5650,420,250)]
import math as _m
K=[];t=-2.
for i,(x,z,y,v) in enumerate(P):
    if i: px,pz,py,pv=P[i-1];t+=_m.dist((x,z,y),(px,pz,py))/((v+pv)/2)
    K.append((t,x,z,y))
print([round(k[0],3) for k in K])
def spline(ts,ys):
    n=len(ts);h=[ts[i+1]-ts[i] for i in range(n-1)]
    a=[0]*n;b=[1]*n;c=[0]*n;d=[0]*n
    for i in range(1,n-1):
        a[i]=h[i-1];b[i]=2*(h[i-1]+h[i]);c[i]=h[i];d[i]=6*((ys[i+1]-ys[i])/h[i]-(ys[i]-ys[i-1])/h[i-1])
    for i in range(1,n):
        m=a[i]/b[i-1];b[i]-=m*c[i-1];d[i]-=m*d[i-1]
    M=[0]*n;M[-1]=d[-1]/b[-1]
    for i in range(n-2,-1,-1):M[i]=(d[i]-c[i]*M[i+1])/b[i]
    return M
ts=[k[0] for k in K];Ms=[spline(ts,[k[j] for k in K]) for j in(1,2,3)]
def ev(t,j):
    ys=[k[j+1] for k in K];M=Ms[j];i=max(0,min(len(ts)-2,max(i for i in range(len(ts)-1) if ts[i]<=t) if t>=ts[0] else 0))
    h=ts[i+1]-ts[i];A=(ts[i+1]-t)/h;B=(t-ts[i])/h
    y=A*ys[i]+B*ys[i+1]+((A**3-A)*M[i]+(B**3-B)*M[i+1])*h*h/6
    dy=(ys[i+1]-ys[i])/h+(-(3*A*A-1)*M[i]+(3*B*B-1)*M[i+1])*h/6
    dd=A*M[i]+B*M[i+1]
    return y,dy,dd
def pose(t):
    P=[ev(t,j) for j in range(3)];x,z,y=(p[0] for p in P);vx,vz,vy=(p[1] for p in P);ax,az,ay=(p[2] for p in P)
    sp=math.hypot(vx,vz);lat=(vx*az-vz*ax)/sp  # +: turning right (east->south)?  heading cw
    bank=math.degrees(math.atan2(lat,9.81))
    return x,y,z,math.sqrt(vx*vx+vy*vy+vz*vz),bank,ay
if __name__=='__main__':
    SEC=22.;worst=(1e9,0)
    for n in range(-240,int(SEC*120)+1):
        t=n/120;x,y,z,s,bk,ay=pose(t);f=floor(x,z);hud=y-max(f if f is not None else 0,0)
        for bx,by,bz,_ in BEA:
            if abs(bx-x)<60 and abs(bz-z)<60: worst=min(worst,(y-by,t))
        if n%60==0: print(f"t{t:5.2f} p({x:6.0f},{y:4.0f},{z:6.0f}) v{s:4.0f} hud{hud:4.0f} bank{bk:+5.1f} ay{ay:+5.1f}")
    print('roof clearance min',worst)
