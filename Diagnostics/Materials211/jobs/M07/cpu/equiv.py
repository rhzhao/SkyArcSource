"""M07 CPU check: original condensate() vs rewritten condensate_at(), float32.
Noise texture is a fixed random mock shared by both (bilinear, repeat)."""
import numpy as np
F=np.float32
rng=np.random.default_rng(7)
TEX=rng.random((256,256,2)).astype(F)
def sat(x): return np.clip(x,F(0),F(1)).astype(F)
def ss(a,b,x):
    t=np.clip((x-F(a))/(F(b)-F(a)),0,1).astype(F); return (t*t*(F(3)-F(2)*t)).astype(F)
def tex(u):  # u: (...,2) uv in [0,1) repeat, bilinear
    q=u*F(256)-F(.5); i=np.floor(q); f=(q-i).astype(F); i=i.astype(np.int64)
    x0=i[...,0]%256;y0=i[...,1]%256;x1=(x0+1)%256;y1=(y0+1)%256
    fx=f[...,0:1];fy=f[...,1:2]
    a=TEX[y0,x0]*(1-fx)+TEX[y0,x1]*fx; b=TEX[y1,x0]*(1-fx)+TEX[y1,x1]*fx
    return (a*(1-fy)+b*fy).astype(F)
def noise3(p):
    i=np.floor(p);f=(p-i).astype(F);a=f*f*(F(3)-F(2)*f)
    u=i[...,:2]+np.array([37,17],F)*i[...,2:3]+a[...,:2]+F(.5)
    v=tex(u/F(256)); return (v[...,0]+(v[...,1]-v[...,0])*a[...,2]).astype(F)
def orig(p,U):
    pulse=U['pulse'];t=U['t'];x=np.abs(p[:,0]);z=p[:,2];y=p[:,1];px=p[:,0]
    u=sat((x-F(1.15))/F(6.54));lip=F(-4.6)+u*F(6.92);chord=(z-lip)/(F(7.87)-F(6.41)*u)
    gate=(pulse[0]+pulse[1]<=F(.005))&((x<=.72)|(x>8.30)|(chord< -.13)|(chord>1.31))
    wing=sat(U['aero'][0]);top=F(1) if U['engw']>=0 else F(-1)
    base=(y-(F(.39)-F(.59)*u))*top
    wingHere=(wing>.006)&(x>1.03)&(x<8.21)&(chord>-.35)&(chord<F(.632)+F(.57)*wing)&(base>F(-.59)-F(.81)*wing)&(base<F(.89)+F(2.12)*wing)
    yy=y+(z-F(1))*np.clip(U['aero'][1],F(-.28),F(.28));slip=np.clip(U['aero'][2],F(-.14),F(.14))
    r=np.hypot(px-z*slip,yy*F(1.18)).astype(F);plume=z-F(4.5)-F(3)*pulse[2]
    shock=pulse[0]+pulse[1]>F(.005)
    wake=shock&(pulse[1]>0)&(plume>-2.01)&(plume<6.01)&(np.abs(r-F(5.14)-F(.38)*plume-F(.83)*pulse[2])<3.47)
    adv=F(1.55)*pulse[2]-F(.68)*pulse[0]+F(.38)*np.sin(F(t*F(9)+pulse[3]))
    pad=F(.64)*(F(.48)+pulse[2])+F(.555)*(F(1.58)+F(2.48)*pulse[2]);dz=z+F(2.94)-adv
    cone=shock&(pulse[0]>0)&(z<11.61)&(r>.67)&(r<10.40)&(dz>F(.94)*r-pad-F(.22))&(dz<F(1.32)*r+pad+F(2.42))
    live=~gate&(wingHere|wake|cone)
    a=np.stack([px,y,z-t*F(10)],-1).astype(F)
    rip=noise3(a*F(.53)+pulse[3]);grit=noise3(a*F(1.39)+rip[:,None]);curl=noise3(a*F(3.81)+grit[:,None])
    vap=(rip-F(.5))*F(.61)+(grit-F(.5))*F(.32)+(curl-F(.5))*F(.18)
    d=np.zeros_like(z)
    th=np.arctan2(yy,px+F(1e-5)).astype(F)
    lobe=F(.41)*np.cos(th*F(3)+pulse[3]+t*F(3))+F(.23)*np.sin(th*F(7)-t*F(3.2))
    sw=np.abs(np.cos(th))
    front=F(-2.94)+adv+r*(F(1.32)-F(.38)*sw*sw)+lobe*(F(.48)+pulse[2]);delta=z-front+vap*(F(1.58)+F(2.48)*pulse[2])
    rim=1-ss(5.6,8.36,r+vap*F(2.5)+lobe);hole=ss(.68,1.68,r)
    inner=ss(-.21,.38,delta)*(1-np.clip((delta-F(.54))/(F(2.96)+vap-F(.54)),0,1)**2*(3-2*np.clip((delta-F(.54))/(F(2.96)+vap-F(.54)),0,1)))
    cut=ss(-.26,.085,vap+F(.132)-pulse[2]*(F(.4)+F(.19)*np.sin(F(6)*th+z)));cap=1-ss(7.4,11.6,z)
    d=d+np.where(cone,pulse[0]*hole*rim*inner*cut*cap*(F(.48)+vap*F(.93)),0)
    shell=np.abs(r-F(5.14)-F(.38)*plume-F(.83)*pulse[2]-F(1.6)*vap-lobe)
    d=d+np.where(wake,pulse[1]*ss(-2,1,plume)*(1-ss(1,6,plume))*(1-ss(.14,1.93,shell))*ss(-.035,.29,vap)*F(.35),0)
    side=np.where(px>0,F(1),F(-1));ph=side*F(1.73)+z*F(1.29)-t*F(5.7)
    skew=side*np.clip(U['aero'][2]*F(1.4)+U['ctly']*F(.17),F(-.26),F(.26))
    q=chord+F(.035)*np.sin(ph)+vap*F(.17)
    span=ss(1.04,1.97,x)*(1-ss(5.33,7.73,x+vap*F(.84)))
    fan=ss(-.067,.125,q)*(1-ss(F(.22)+F(.19)*wing,F(.5)+F(.57)*wing,q));rise=ss(-.03,.35,q)
    dx=x-(F(2.12)+F(1.55)*rise+F(.38)*q+skew);arch=np.exp(F(-.43)*dx*dx)
    thick=F(.14)+(F(.33)+F(.57)*arch)*wing;lift=F(.146)+F(.09)*wing+rise*wing*(F(.29)+F(.84)*arch)
    center=lift+vap*(F(.21)+F(.69)*rise)+F(.092)*np.sin(ph)*rise
    fall=1-np.clip((np.abs(base-center)-F(.057))/(thick-F(.057)),0,1)**2*(3-2*np.clip((np.abs(base-center)-F(.057))/(thick-F(.057)),0,1))
    fr=ss(-.15,.17,vap+F(.19)-F(.42)*q+F(.17)*arch-F(.095)*u)
    st=F(.5)+F(.5)*np.cos((base-lift)*F(6)+u*F(8)+vap*F(5))
    ridge=(1-ss(.045,.36,np.abs(base-F(.22)-F(.19)*rise)))*(1-ss(.07,.31,np.abs(q-F(.1))))
    d=d+np.where(wingHere,wing*span*(1+skew)*(fan*fall*(F(.12)+F(1.51)*fr+vap+F(.15)*st)+F(.53)*ridge),0)
    return np.where(live,np.maximum(0,d),0).astype(F), live
def new(p,U):
    # Transcribed from new_condensate.wgsl + angle_identity.wgsl.
    pulse=U['pulse'];t=U['t'];x=np.abs(p[:,0]);z=p[:,2];y=p[:,1];px=p[:,0]
    wing=sat(U['aero'][0]);shock=pulse[0]+pulse[1]>F(.005)
    adv=F(1.55)*pulse[2]-F(.68)*pulse[0]+F(.38)*np.sin(F(t*F(9)+pulse[3]))
    phi1=pulse[3]+t*F(3);phi2=t*F(3.2)
    f=dict(wake_on=shock and pulse[1]>0,cone_on=shock and pulse[0]>0,wing_on=wing>.006,live=(wing>.006) or shock,
      top=F(1) if U['engw']>=0 else F(-1),tilt=np.clip(U['aero'][1],F(-.28),F(.28)),slip=np.clip(U['aero'][2],F(-.14),F(.14)),
      skew=np.clip(U['aero'][2]*F(1.4)+U['ctly']*F(.17),F(-.26),F(.26)),
      chord_hi=F(.632)+F(.57)*wing,base_lo=F(-.59)-F(.81)*wing,base_hi=F(.89)+F(2.12)*wing,
      fan_lo=F(.22)+F(.19)*wing,fan_hi=F(.5)+F(.57)*wing,lift0=F(.146)+F(.09)*wing,pz3=F(3)*pulse[2],pz83=F(.83)*pulse[2],
      pad=F(.64)*(F(.48)+pulse[2])+F(.555)*(F(1.58)+F(2.48)*pulse[2]),front0=F(-2.94)+adv,lg=F(.48)+pulse[2],smear=F(1.58)+F(2.48)*pulse[2],
      c1=np.cos(phi1),s1=np.sin(phi1),c2=np.cos(phi2),s2=np.sin(phi2))
    u=sat((x-F(1.15))/F(6.54));lip=F(-4.6)+u*F(6.92);chord=(z-lip)/(F(7.87)-F(6.41)*u)
    base=(y-(F(.39)-F(.59)*u))*f['top']
    wingHere=f['wing_on']&(x>1.03)&(x<8.21)&(chord>-.35)&(chord<f['chord_hi'])&(base>f['base_lo'])&(base<f['base_hi'])&(shock|~(chord< -.13))
    yy=y+(z-F(1))*f['tilt'];r=np.hypot(px-z*f['slip'],yy*F(1.18)).astype(F)
    plume=z-F(4.5)-f['pz3'];ring=r-F(5.14)-F(.38)*plume-f['pz83']
    wake=f['wake_on']&(plume>-2.01)&(plume<6.01)&(np.abs(ring)<3.47)
    dz=z+F(2.94)-adv
    cone=f['cone_on']&(z<11.61)&(r>.67)&(r<10.40)&(dz>F(.94)*r-f['pad']-F(.22))&(dz<F(1.32)*r+f['pad']+F(2.42))
    live=f['live']&(wingHere|wake|cone)
    a=np.stack([px,y,z-t*F(10)],-1).astype(F)
    rip=noise3(a*F(.53)+pulse[3]);grit=noise3(a*F(1.39)+rip[:,None]);curl=noise3(a*F(3.81)+grit[:,None])
    vap=(rip-F(.5))*F(.61)+(grit-F(.5))*F(.32)+(curl-F(.5))*F(.18)
    w=np.stack([px+F(1e-5),yy],-1);h2=(w*w).sum(-1)
    cs=np.where((h2>0)[:,None],w/np.sqrt(np.maximum(h2,F(1e-38)))[:,None],np.array([1,0],F)).astype(F)
    cc=cs[:,0]**2;c3=cs[:,0]*(4*cc-3);s3=cs[:,1]*(4*cc-1);c6=c3*c3-s3*s3;s6=2*s3*c3
    c7=c6*cs[:,0]-s6*cs[:,1];s7=s6*cs[:,0]+c6*cs[:,1]
    lobe=F(.41)*(c3*f['c1']-s3*f['s1'])+F(.23)*(s7*f['c2']-c7*f['s2'])
    front=f['front0']+r*(F(1.32)-F(.38)*cc)+lobe*f['lg'];delta=z-front+vap*f['smear']
    rim=1-ss(5.6,8.36,r+vap*F(2.5)+lobe);hole=ss(.68,1.68,r)
    e=np.clip((delta-F(.54))/(F(2.96)+vap-F(.54)),0,1);inner=ss(-.21,.38,delta)*(1-e*e*(3-2*e))
    cut=ss(-.26,.085,vap+F(.132)-pulse[2]*(F(.4)+F(.19)*(s6*np.cos(z)+c6*np.sin(z))));cap=1-ss(7.4,11.6,z)
    d=np.where(cone,pulse[0]*hole*rim*inner*cut*cap*(F(.48)+vap*F(.93)),0)
    shell=np.abs(ring-F(1.6)*vap-lobe)
    d=d+np.where(wake,pulse[1]*ss(-2,1,plume)*(1-ss(1,6,plume))*(1-ss(.14,1.93,shell))*ss(-.035,.29,vap)*F(.35),0)
    side=np.where(px>0,F(1),F(-1));ph=side*F(1.73)+z*F(1.29)-t*F(5.7);wave=np.sin(ph);skew=side*f['skew']
    q=chord+F(.035)*wave+vap*F(.17)
    span=ss(1.04,1.97,x)*(1-ss(5.33,7.73,x+vap*F(.84)))
    fan=ss(-.067,.125,q)*(1-ss(f['fan_lo'],f['fan_hi'],q));rise=ss(-.03,.35,q)
    dx=x-(F(2.12)+F(1.55)*rise+F(.38)*q+skew);arch=np.exp(F(-.43)*dx*dx)
    thick=F(.14)+(F(.33)+F(.57)*arch)*wing;lift=f['lift0']+rise*wing*(F(.29)+F(.84)*arch)
    center=lift+vap*(F(.21)+F(.69)*rise)+F(.092)*wave*rise
    g=np.clip((np.abs(base-center)-F(.057))/(thick-F(.057)),0,1);fall=1-g*g*(3-2*g)
    fr=ss(-.15,.17,vap+F(.19)-F(.42)*q+F(.17)*arch-F(.095)*u)
    st=F(.5)+F(.5)*np.cos((base-lift)*F(6)+u*F(8)+vap*F(5))
    ridge=(1-ss(.045,.36,np.abs(base-F(.22)-F(.19)*rise)))*(1-ss(.07,.31,np.abs(q-F(.1))))
    d=d+np.where(wingHere,wing*span*(1+skew)*(fan*fall*(F(.12)+F(1.51)*fr+vap+F(.15)*st)+F(.53)*ridge),0)
    return np.where(live,np.maximum(0,d),0).astype(F), live
worst=0.;mism=0;tot=0;nz=0
cases=[]
for k in range(400):
    pul=rng.random(4).astype(F)*np.array([1,1,1,6.28],F)
    mode=k%5
    if mode==0: pul[0]=pul[1]=F(0)                    # wing only
    if mode==1: pul[0]=F(.0025);pul[1]=F(.0025)       # exactly at the welded threshold
    if mode==2: pul[0]=F(.003);pul[1]=F(.0021)        # just above
    if mode==3: pul[1]=F(0)                           # cone only
    U=dict(pulse=pul,t=F(rng.random()*600),aero=(rng.random(3)*np.array([1.2,.8,.4])-np.array([.1,.4,.2])).astype(F),
           engw=F(rng.random()-.3),ctly=F(rng.random()*2-1))
    if k%7==0: U['aero'][0]=F(0)
    p=(rng.random((4000,3))*np.array([20,17,21.3])-np.array([10,8.5,6.3])).astype(F)
    a,la=orig(p,U);b,lb=new(p,U)
    mism+=int((la!=lb).sum());tot+=len(p);nz+=int((a>0).sum())
    worst=max(worst,float(np.abs(a-b).max()))
print(f"samples={tot} nonzero={nz} support_mismatch={mism} max|d_orig-d_new|={worst:.3g}")
# Angle identity alone
th=rng.random(10**6).astype(F)*F(2*np.pi)-F(np.pi);R=rng.random(10**6).astype(F)*F(10)+F(.01)
x=R*np.cos(th);y=R*np.sin(th);t0=np.arctan2(y,x)
h=np.sqrt(x*x+y*y);c=x/h;s=y/h;cc=c*c;c3=c*(4*cc-3);s3=s*(4*cc-1);c6=c3*c3-s3*s3;s6=2*s3*c3;c7=c6*c-s6*s;s7=s6*c+c6*s
print("max|cos3-c3|",float(np.abs(np.cos(3*t0)-c3).max()),"max|sin7-s7|",float(np.abs(np.sin(7*t0)-s7).max()),"max|sin6-s6|",float(np.abs(np.sin(6*t0)-s6).max()))
