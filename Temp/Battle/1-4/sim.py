# Port of weapons.rs for the four test setups. Level planes, identity attitude.
import math
DT=1/120;M=0xffffffff
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def ln(a):return math.sqrt(dot(a,a))
def unit(a):return mul(a,1/ln(a))
def ang(a,b):return math.acos(max(-1,min(1,dot(a,b)/ln(a)/ln(b))))
def cross(a,b):return(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def chance(a,b):
    h=(a*0x9e3779b9&M)^(b*0x85ebca6b&M)
    h=((h^h>>16)*0x45d9f3b5)&M;h=((h^h>>15)*0x2c1b3c6d)&M
    return((h^h>>16)>>8)/(1<<24)
def lead(to,v,sp):
    t=ln(to)/sp
    for _ in range(3):t=min(ln(add(to,mul(v,t)))/sp,30)
    return add(to,mul(v,t))
SH=[((0,.2,-1.4),(2,1,9)),((0,.1,2),(8,.8,2.2)),((0,1.3,5.8),(4.7,2,1.9))]
def strike(a,b,pad):
    d=sub(b,a);first=None
    for i,(c,h) in enumerate(SH):
        o=sub(a,c);e,l=0,1
        for k in range(3):
            H=h[k]+pad
            if abs(d[k])<1e-6:
                if abs(o[k])>H:l=-1
            else:
                u,v=(-H-o[k])/d[k],(H-o[k])/d[k];e=max(e,min(u,v));l=min(l,max(u,v))
        if e<=l and(first is None or e<first[0]):first=(e,i,tuple(c[k]+max(-h[k],min(h[k],o[k]+d[k]*e)) for k in range(3)))
    return first
def spot(i):
    r=chance(i,7);s=-1 if r<.4 else 1
    return(7.2*s,.1,2) if r<.8 else(0,1,5)
MOT={'R':(8,120,1100,12,300,34),'I':(4,160,850,20,350,13)}
def missile(kind,gap,x,flare=False,mid=1001,locked=True,tv=(0,0,-250),turn_g=0):
    p1=(0,4500,0);p5=(x,4500,-gap);v1=(0,0,-250)
    side=1 if mid%2==0 else -1
    b,a,top,dr,turn,ttl=MOT[kind];p=None;age=0;tgt=5 if locked else None;flares=[];cd=0;cnt=mid;dec=None;used=0;t=0
    while t<40:
        t+=DT;p1=add(p1,mul(v1,DT))
        if turn_g:
            w=turn_g*9.81/ln(tv)*DT;tv=(tv[0]*math.cos(w)-tv[2]*math.sin(w),0,tv[0]*math.sin(w)+tv[2]*math.cos(w))
        p5=add(p5,mul(tv,DT));cd-=DT
        if p is None:p=add(p1,(2.5*side,-1.5,0));v=(0,0,-290)
        if flare and tgt==5 and age>1 and cd<=0:
            cd=.2;cnt+=1;used+=1;s=1 if cnt%2==0 else -1
            flares.append([cnt,add(p5,(1.2*s,-.8,5)),add(mul(tv,.8),(18*s,-22,0)),0])
            if ln(sub(p,p5))<(4000 if kind=='I' else 6000) and chance(mid,cnt)<(.45 if kind=='I' else .2):tgt=cnt;dec=(round(t,2),round(ln(sub(p,p5))))
        snap=[(f[0],f[1],f[2]) for f in flares]
        for f in flares:
            f[3]+=DT;q=mul(f[2],math.exp(-1.2*DT));f[2]=(q[0],q[1]-8*DT,q[2]);f[1]=add(f[1],mul(f[2],DT))
        flares=[f for f in flares if f[3]<=4]
        age+=DT
        if age>ttl:return('ttl',dec,used,round(t,2))
        sp=ln(v);n=min(sp+a*DT,max(top,sp)) if age<b else max(sp-dr*DT,min(sp,250));v=mul(v,n/sp);sp=n;nose=unit(v);want=None
        if tgt==5:sp5=spot(mid);want=(add(p5,sp5),tv)
        elif tgt:
            g=[f for f in snap if f[0]==tgt];want=(g[0][1],g[0][2]) if g else None
        if want and ang(nose,sub(want[0],p))<math.radians(75):
            w=unit(lead(sub(want[0],p),want[1],sp));an=ang(nose,w);lim=turn/sp*DT
            if an>lim:
                ax=unit(cross(nose,w));w=add(mul(nose,math.cos(lim)),mul(cross(ax,nose),math.sin(lim)))
            v=mul(unit(w),sp)
        else:tgt=None
        q=add(p,mul(v,DT))
        la=sub(p,sub(p5,mul(tv,DT)));lb=sub(q,p5)
        h=strike(la,lb,1.5)
        if h:return('hit',['body','wing','tail'][h[1]],tuple(round(c,1) for c in h[2]),dec,used,round(t,2),round(ln(v)))
        if tgt==5:
            d=sub(lb,la);u=-dot(sub(la,spot(mid)),d)/dot(d,d);ms=ln(sub(add(la,mul(d,u)),spot(mid)))
            if 0<=u<=1 and ms<12:return('fuze',round(ms,1),dec,used,round(t,2))
        if tgt and tgt!=5 and snap and any(f[0]==tgt and ln(sub(q,f[1]))<12 for f in snap):return('flare',dec,used,round(t,2),'plane at',round(ln(sub(q,p5))))
        p=q
    return'?'
print('radar test',missile('R',9000,1800),missile('R',9000,1800,locked=False))
print('ir test',missile('I',2500,500),missile('I',2500,500,locked=False))
print('flare test',missile('I',3000,0,True))
print('radar max tail/head',missile('R',25000,0),missile('R',25000,0,tv=(0,0,250)),'ir 8km',missile('I',8000,0),missile('I',8000,0,tv=(0,0,250)))
print('radar 5km',missile('R',5000,0),'ir .8',missile('I',800,0),'9g',missile('I',3000,0,turn_g=9),missile('R',9000,0,turn_g=9))
from collections import Counter
for k,g in(('I',2500),('R',9000)):
    c=Counter();n=Counter()
    for m in range(1001,1201):
        o=missile(k,g,0,True,m);c[o[0]]+=1
        o=missile(k,g,0,False,m);n[o[0],o[1] if o[0]=='hit' else '']+=1
    print(k,'with flares',c,'without',n)
