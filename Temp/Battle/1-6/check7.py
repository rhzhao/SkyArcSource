# Independent checks for the 1-7 review: 1976 density by geometric height, and a port of broken.rs advance().
import math
import sys
def rho(z):
    r=6356766.;h=r*z/(r+z);t,p,b=288.15,101325.,0.
    for top,l in [(11e3,-.0065),(20e3,0),(32e3,.001),(47e3,.0028)]:
        d=min(h,top)-b;u=t+d*l
        p*=math.exp(-9.80665*d/(287.05287*t)) if l==0 else (u/t)**(-9.80665/(287.05287*l))
        t=u
        if h<=top:break
        b=top
    return p/287.05287/t
for z,e in [(0,1.225),(5e3,.73643),(1e4,.41351),(2e4,.08891),(35e3,.0084634),(45e3,.0019663)]: print(z,rho(z),f"{rho(z)/e-1:.1e}")
V=lambda *a:list(a)
def rot(q,v):
    x,y,z,w=q;tx,ty,tz=2*(y*v[2]-z*v[1]),2*(z*v[0]-x*v[2]),2*(x*v[1]-y*v[0])
    return [v[0]+w*tx+y*tz-z*ty,v[1]+w*ty+z*tx-x*tz,v[2]+w*tz+x*ty-y*tx]
def mul(a,b):
    x,y,z,w=a;X,Y,Z,W=b
    return [w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z]
dot=lambda a,b:sum(i*j for i,j in zip(a,b))
def run(body,y0,wind=(8,0,0),v0=220.,floor=0.):
    p=[137.,y0,9380.];q=[0,0,0,1.];v=[0,0,-v0];s=[0,0,0];dt=1/120;log={};k=0;vmax=0
    while p[1]>floor and k<120*200:
        air=[a-b for a,b in zip(v,wind)];sp=math.sqrt(dot(air,air));d=[a/sp for a in air]if sp else [0]*3
        r=rho(max(p[1],0));P=.5*r*sp*sp;up=rot(q,[0,1,0]);f=rot(q,[0,0,-1]);face=dot(up,d);br=max(0,1-dot(f,d)**2)
        if body in'LR': 
            i=1 if body=='L' else -1;D,L,R=.00045+.0012*br,.00022,[-.42,.3*i,3.3*i]
        elif body=='T':D,L,R=.0004+.0018*br,.0003,[-1.9,.5,.35]
        elif body=='B':D,L,R=.00035+.0016*br,.00032,[-.5,.12,.85]
        else:D,L,R=.003+.015*abs(face),0,[5.7,-1.4,2.4]
        c=1/(1+.5*r*D*sp*dt);la=min(P*L,9)*max(0,dot(f,d))
        nv=[w+a*c+(u-e*face)*la*dt for w,a,u,e in zip(wind,air,up,d)];nv[1]-=9.80665*dt
        fl=min(1.5,math.sqrt(P/20000));m=1-math.exp(-2.6*fl*dt);ns=[a+(b*fl-a)*m for a,b in zip(s,R)]
        p=[a+(b+c2)*.5*dt for a,b,c2 in zip(p,v,nv)]
        h=[(a+b)*.5*dt for a,b in zip(s,ns)];n=math.sqrt(dot(h,h));g=math.sin(n/2)/n if n else 0
        q=mul(q,[h[0]*g,h[1]*g,h[2]*g,math.cos(n/2)]);n=math.sqrt(dot(q,q));q=[a/n for a in q]
        v,s=nv,ns;k+=1
        if k==60:log=dict(righty=round(rot(q,[1,0,0])[1],2),fwdy=round(rot(q,[0,0,-1])[1],2),spin=round(math.sqrt(dot(s,s)),2),v=[round(a)for a in v])
    return dict(body=body,y0=y0,t=round(k/120,1),dist=round(9380-p[2]),v=[round(a)for a in v],spin=round(math.sqrt(dot(s,s)),1),half=log)
for y in (250,2500):
    for b in 'LRTBF':print(run(b,y))
