# Numerical prototype of air.rs (same formulas). Not a substitute for cargo test.
import numpy as np, math, sys
B='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/base/'
H=np.fromfile(B+'fixtures/world/heights.u16','<u2').reshape(1025,1025)/16-256
def ground(x,z):
    u=min(max(x/32+512,0),1023.99);v=min(max(z/32+512,0),1023.99);i=int(u);j=int(v);a=u-i;b=v-j
    return H[j,i]*(1-a)*(1-b)+H[j,i+1]*a*(1-b)+H[j+1,i]*(1-a)*b+H[j+1,i+1]*a*b
def floor(x,z): return max(ground(x,z),0.)
G=9.81
V=lambda *a:np.array(a,float)
Y=V(0,1,0)
def norm(a,d=None):
    l=math.sqrt(a@a); return a/l if l>1e-6 else d
def cross(a,b): return V(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def clamp(x,a,b): return min(max(x,a),b)
def smooth(a,b,x): t=clamp((x-a)/(b-a),0,1); return t*t*(3-2*t)
def horiz(a,d): return norm(V(a[0],0,a[2]),d)
class P: pass
def alpha_per_g(v): return clamp(.035*(250/v)**2,.012,.09)
def make(i,team,p,h,v,role='F'):
    o=P();o.id=i;o.team=team;o.role=role;o.p=p;o.v=h*v;o.u=Y.copy();o.a=alpha_per_g(v);o.n=1;return o
def margin(x,z):
    if 64-250<=x<=4736+250 and -5536-250<=z<=-384+250: return 260.
    return 35. if ground(x,z)<0 else 95.
def terrain(p,dir,speed,want):
    if p[1]>5000: return want
    ahead=horiz(dir,horiz(want,V(0,0,-1))); side=horiz(want,ahead)
    def room(h,d):
        x=p[0]+h[0]*d;z=p[2]+h[2]*d;return p[1]-floor(x,z)-margin(x,z)
    def need(h,times):
        m=-9.
        for t in times:
            k=-room(h,speed*t)/(speed*t);m=max(m,k if k>0 else 4*k)
        return m
    near=min(room(ahead,speed*t) for t in (0,1.,2.5))
    c=clamp(1-max(near-max(-dir[1]*speed,0)*.7,0)*35/speed**2,.05,1)
    lim=-math.sqrt(1-c*c)/c if near>0 else -near/(speed*1.5)
    far=max(need(ahead,(3,5,8,12)),need(side,(3,6)))
    if far>.9:
        r=cross(ahead,Y)
        side=min((norm(ahead*.6+r*sg*.8) for sg in (1,-1)),key=lambda h:need(h,(2,4,7)))
    s=max(lim,far)
    w=math.hypot(want[0],want[2]);cur=want[1]/max(w,1e-4)
    if cur>=s and far<=.9: return want
    s=clamp(max(s,cur),-20,2.5)
    return norm(V(side[0],s,side[2]))
def steer(o,want,vw,gmax,dt):
    aw=o.role=='A'
    v=math.sqrt(o.v@o.v);dir=o.v/v
    u=norm(o.u-dir*(o.u@dir))
    h=V(dir[0],0,dir[2]);w=V(want[0],0,want[2]);lh=math.sqrt(h@h);lw=math.sqrt(w@w)
    if lh>.3 and lw>.3:
        h=h/lh;w=w/lw;psi=math.atan2(cross(h,w)[1],h@w)
        if abs(psi)>1.75:
            left=cross(Y,h);sg=(1 if u@left>=0 else -1) if abs(psi)>2.9 else math.copysign(1,psi)
            want=norm((h*math.cos(1.4)+left*sg*math.sin(1.4))*lw+Y*want[1])
    dot=want@dir;perp=want-dir*dot;s=math.sqrt(perp@perp);th=math.atan2(s,dot)
    pd=perp/s if s>1e-5 else (V(0,0,0) if dot>0 else cross(dir,u))
    k=.35 if aw else 2.0
    a=pd*min(v*k*th,gmax*G*.92)
    up=norm(Y-dir*dir[1],u);rt=cross(dir,up)
    L=a+up*G*math.sqrt(max(1-dir[1]**2,0))
    lv=L@up;ll=L@rt
    fl=(.3 if not aw else .7)*G
    if not aw: fl=fl+(-gmax*G-fl)*smooth(.45,.95,th)
    lv2=max(lv,fl)
    if aw: ll=clamp(ll,-lv2*math.tan(.47),lv2*math.tan(.47))
    T=norm(up*lv2+rt*ll,u)
    e=math.atan2(cross(u,T)@dir,u@T)
    rate=clamp((.8 if aw else 4.)*e,-(.2 if aw else 2.4),(.2 if aw else 2.4))
    r=rate*dt
    u=u*math.cos(r)+cross(dir,u)*math.sin(r)
    kk=alpha_per_g(v)
    nd=clamp((up*lv+rt*ll)@u/G,.4 if aw else -1.,1.35 if aw else gmax)
    ad=clamp(nd*kk,-.12,.4)
    da=clamp((ad-o.a)*(1-math.exp(-dt/(.8 if aw else .22))),-.9*dt,.9*dt)
    o.a+=da;n=o.a/kk
    acc=u*n*G-(Y-dir*dir[1])*G
    lo,hi=(-1.5,2.5) if aw else (-8.,11.)
    drag=(.4 if aw else .09)*n*n*0+(.0 if aw else .09*n*n)
    at=clamp(.8*(vw-v),lo-G*dir[1]-drag,hi-G*dir[1]-drag)
    v2=clamp(v+at*dt,110.,450.)
    d2=norm(dir+acc*dt/v)
    o.u=norm(u-d2*(u@d2));nv=d2*v2
    o.p=o.p+(o.v+nv)*.5*dt;o.v=nv;o.n=n;o.rate=rate
def track(p,c,ax,half,r):
    q=V(p[0]-c[0],0,p[2]-c[1]);axv=V(ax[0],0,ax[1])
    d=q-axv*clamp(q@axv,-half,half);rho=math.sqrt(d@d);n=d/rho if rho>1 else V(ax[1],0,-ax[0])
    t=V(n[2],0,-n[0]);s=clamp((rho-r)/1500,-1,1)
    return t*math.sqrt(1-s*s)-n*s
def sep(o,all):
    w=V(0,0,0)
    for q in all:
        if q is o: continue
        r=o.p-q.p;dv=o.v-q.v;R=60. if o.role=='F' and q.role=='F' else 500.
        t=clamp(-(r@dv)/max(dv@dv,1e-3),0,3);m=r+dv*t;l=math.sqrt(m@m)
        if l<R:
            f=norm(o.v);d=norm(m-f*(m@f),None)
            if d is None: d=norm(cross(f,Y))
            w=w+d*(1-l/R)*.8
    return w
SLOT={'B':[(0,0,0),(60,6,110),(-70,3,90),(125,12,-45)],'R':[(0,0,0),(220,30,-180),(-240,20,-200),(40,60,-420)]}
def follow(o,l):
    h=horiz(l.v,V(0,0,-1));r=cross(h,Y);s=SLOT[o.team];a=s[(o.id-1)%4];b=s[(l.id-1)%4]
    slot=l.p+r*(a[0]-b[0])+Y*(a[1]-b[1])+h*(a[2]-b[2])
    slot[1]=max(slot[1],floor(slot[0],slot[2])+margin(slot[0],slot[2]))
    e=slot-o.p;c=e*.35;m=math.sqrt(c@c)
    if m>130: c=c*130/m
    d=V(l.v[0],l.v[1],l.v[2])+c
    far=norm(e,h);k=smooth(300,1200,math.sqrt(e@e))
    v=math.sqrt(d@d);dn=norm(d,h)
    w=norm(dn*(1-k)+far*k,h);v=max(v,260*k);v=clamp(v,150,380);off=math.acos(clamp(w@norm(o.v),-1,1));j=smooth(.5,1.2,off)
    return w,v+(min(v,220)-v)*j,slot
def run_form(T,player,pre=None):
    pl=P();pl.id=1;pl.team='B';pl.role='F'
    pl.p,pl.v=player(0);pl.u=Y
    h=horiz(pl.v,V(0,0,-1));r=cross(h,Y);ws=[]
    for i in (2,3,4):
        s=SLOT['B'][i-1];p=pl.p+r*s[0]+Y*s[1]+h*s[2];p[1]=max(p[1],floor(p[0],p[2])+margin(p[0],p[2]))
        ws.append(make(i,'B',p,h,242))
    dt=1/60;mx=0;low=1e9;hist=[];ming=9;maxg=-9;mdist=1e9
    for k in range(int(T/dt)):
        t=k*dt;pl.p,pl.v=player(t);al=[pl]+ws;old=[]
        cm=[]
        for o in ws:
            w,s,slot=follow(o,pl);w=norm(w+sep(o,al));w=terrain(o.p,norm(o.v),math.sqrt(o.v@o.v),w);cm.append((w,s,slot))
        for o,(w,s,slot) in zip(ws,cm):
            steer(o,w,s,7.,dt);low=min(low,o.p[1]-floor(o.p[0],o.p[2]));ming=min(ming,o.n);maxg=max(maxg,o.n)
            mdist=min(mdist,min(math.dist(o.p,q.p) for q in al if q is not o))
        if k%300==0: hist.append((round(t),[round(math.dist(o.p,c[2])) for o,c in zip(ws,cm)],[round(math.degrees(math.atan2(-(o.u@cross(norm(o.v),Y)),o.u[1]))) for o in ws]))
    print('low',round(low),'g',round(ming,2),round(maxg,2),'mindist',round(mdist));[print(x) for x in hist]
if __name__=='__main__':
    print('straight');run_form(35,lambda t:(V(137,8.6,9380-242*t),V(0,0,-242.)))
    print('over city+hills');run_form(80,lambda t:(V(137,1500.,9380-242*t),V(0,0,-242.)))
    w=.12;R=242/w
    print('turn 7deg/s');run_form(60,lambda t:(V(137+R*(1-math.cos(w*t)) if 1 else 0,1800.,9380-R*math.sin(w*t)),V(242*math.sin(w*t),0,-242*math.cos(w*t))))
    w=.3;R3=242/w
    print('turn 17deg/s');run_form(40,lambda t:(V(137+R3*(1-math.cos(w*t)),1800.,9380-R3*math.sin(w*t)),V(242*math.sin(w*t),0,-242*math.cos(w*t))))
    # ordered turn
    for want in (V(1,0,0),V(0,0,1),V(0,-.8,-.6),V(.3,.9,0)):
        o=make(2,'B',V(0,2500.,6000),V(0,0,-1),240);want=norm(want);out=[];low=1e9;mr=0;prev=0
        for k in range(120*20):
            wd=terrain(o.p,norm(o.v),math.sqrt(o.v@o.v),want);steer(o,wd,300,7.5,1/120)
            low=min(low,o.p[1]-floor(o.p[0],o.p[2]))
            if k%120==0 and k<120*12: out.append((k//120,round(math.degrees(math.acos(clamp(norm(o.v)@want,-1,1)))),round(o.n,1),round(math.sqrt(o.v@o.v)),round(o.p[1])))
        print('order',want,'low',round(low));print(out)
    # loiter around slow leader
    ws=[make(i,'B',V(1160+60*i,500.,7600-100*i),V(0,0,-1),220) for i in (2,3,4)];low=md=9e9;far=0
    for k in range(60*120):
        for o in ws:
            y=max(25+350+60*o.id,floor(o.p[0],o.p[2])+margin(o.p[0],o.p[2]))
            w=track(o.p,(1160,7610),(0,1),0,2500);w[1]=clamp((y-o.p[1])/900,-.3,.3)
            w=terrain(o.p,norm(o.v),math.sqrt(o.v@o.v),norm(norm(w)+sep(o,ws)));steer(o,w,200,5,1/60)
            low=min(low,o.p[1]-floor(o.p[0],o.p[2]));far=max(far,math.hypot(o.p[0]-1160,o.p[2]-7610))
        md=min(md,min(math.dist(a.p,b.p) for a in ws for b in ws if a is not b))
    print('loiter low',low,'far',far,'min',md,[o.p.round() for o in ws])
    # head-on merge
    a=make(5,'R',V(0,800.,0),V(0,0,1),240);b=make(2,'B',V(0,800.,6000),V(0,0,-1),240);md=9e9
    for k in range(120*20):
        wa=norm(V(0,0,1)+sep(a,[a,b]));wb=norm(V(0,0,-1)+sep(b,[a,b]))
        steer(a,wa,240,7,1/120);steer(b,wb,240,7,1/120);md=min(md,math.dist(a.p,b.p))
    print('merge',md)
    # awacs
    for cz in (14000,-14000):
        o=make(9,'B',V(0,6500.,cz+5200),V(1,0,0),165,'A');mb=0;ys=[];ext=[0,0];wz=[]
        for k in range(30*600):
            w=track(o.p,(0,cz),(1,0),4000,5200);w[1]=clamp((6500-o.p[1])/2000,-.1,.1);steer(o,norm(w),165,1.35,1/30)
            mb=max(mb,math.acos(clamp(o.u[1],-1,1)));ys.append(o.p[1]);wz.append(o.p[2]);ext=[min(ext[0],o.p[0]),max(ext[1],o.p[0])]
        print('awacs bank',math.degrees(mb),min(ys),max(ys),ext,min(wz),max(wz))
    # red patrol
    o=make(5,'R',V(480,300.,380),V(0,0,1),240);low=9e9;out=[]
    for k in range(60*240):
        w=track(o.p,(0,9500),(0,1),1500,2800);w[1]=clamp((600-o.p[1])/1500,0,.2) if o.p[1]<600 else clamp((1800-o.p[1])/1500,-.2,0)
        w=terrain(o.p,norm(o.v),math.sqrt(o.v@o.v),norm(w));steer(o,w,240,5,1/60);low=min(low,o.p[1]-floor(o.p[0],o.p[2]))
        if k%600==0: out.append(tuple(int(c) for c in o.p)+(round(o.n,1),))
    print('red low',low,out)
