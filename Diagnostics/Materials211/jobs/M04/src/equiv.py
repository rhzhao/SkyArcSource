# CPU transliteration of OLD (frozen) and NEW (M04) air_fs / canopy_fs with shared
# deterministic stubs for every external helper. Checks branch logic + algebra.
import numpy as np, random, math, sys
V=lambda *a: np.array(a,dtype=np.float64)
def sat(x): return min(max(x,0.),1.)
def clamp(x,a,b): return np.minimum(np.maximum(x,a),b)
def smoothstep(a,b,x):
    t=np.clip((x-a)/(b-a),0.,1.); return t*t*(3-2*t)
def mix(a,b,t): return a*(1-t)+b*t
def norm(v): return v/np.linalg.norm(v)
def dot(a,b): return float(np.dot(a,b))
def reflect(i,n): return i-2*dot(n,i)*n
def refract(i,n,eta):
    k=1-eta*eta*(1-dot(n,i)**2)
    return np.zeros(3) if k<0 else eta*i-(eta*dot(n,i)+math.sqrt(k))*n
def fract(x): return x-np.floor(x)
def sq(x): return x*x
def pw(x,y): return np.power(x,y) if np.all(np.asarray(x)>=0) else float('nan')
PI=3.14159265
MOON=V(-.48,.60,-.64)
class G: pass
g=G()
def noise(p): return float(fract(math.sin(p[0]*12.9898+p[1]*78.233)*43758.5453))
def fbm(p): return .5*noise(p)+.25*noise(p*2.1)
def skyBase(r): return V(.3+.2*r[1],.4+.1*r[0],.6+.2*abs(r[2]))
def horizon(): return V(.2,.25,.3) if not at_night() else V(.008,.017,.042)
def tonemap(c):
    x=np.maximum(0,c*1.02); return np.clip((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0,1)
def sunset(): return g.sunsetflag
def at_night(): return g.sun[3]==0. and not sunset()
def no_direct_sun(): return g.sun[3]<=0.
def sunColor():
    if no_direct_sun(): return V(0,0,0)
    return V(1.,.8,.6)*(1-.1*g.climate[0])
def late_fill(): return V(.9,.85,1.)*(1+.1*g.atmosphere[1])
def marine_drift(): return V(3.,4.)
def moon_strength(): return .7
def fuselage_sun(p,n,nl): return 1. if no_direct_sun() else g.fs
def sun_visibility(p): return 0. if no_direct_sun() else g.sv
def town_sun(p,d): return 1. if no_direct_sun() else g.ts
def district_shadow(p): return 1. if no_direct_sun() else g.ds
def night_air_reflection(p,n,r,rough): return V(.2,.3,.1)*(1-.85*rough)+.05*abs(r)
class Mist: pass
def mist_volume(rd,stop,px):
    m=Mist(); m.color=np.array([.3,.3,.35,.4]); return m
def band(x,w,aa): return 1.-smoothstep(w,w+aa,abs(fract(x+.5)-.5))
def fwidth_uv(uv): return np.abs(V(math.sin(uv[0]*3),math.cos(uv[1]*5)))*.02
def brdf_old(n,v,l,rough,f0):
    h=norm(v+l);nh=sat(dot(n,h));nv=max(.001,dot(n,v));nl=max(.001,dot(n,l))
    a2=sq(rough*rough);k=sq(rough+1.)*.125
    d=a2/(PI*sq(nh*nh*(a2-1.)+1.))
    f=f0+(1.-f0)*pw(1.-sat(dot(v,h)),5.)
    return f*d/(4.*mix(nv,1.,k)*mix(nl,1.,k))
def brdf_new(n,v,l,rough,f0):
    h=norm(v+l);nh=sat(dot(n,h));nv=max(.001,dot(n,v));nl=max(.001,dot(n,l))
    a2=sq(rough*rough);k=sq(rough+1.)*.125
    d=a2/(PI*sq(nh*nh*(a2-1.)+1.))
    e=1.-sat(dot(v,h));e2=e*e
    f=f0+(1.-f0)*(e2*e2*e)
    return f*d/(4.*mix(nv,1.,k)*mix(nl,1.,k))
def lobe(lg,k): return 2.0**(k*lg)
def log2(x): return -math.inf if x<=0 else math.log2(x)
def sel(f,t,c): return t if c else f

def common(s):
    p=s.local;x=abs(p[0]);z=p[2]
    v=norm(g.eye-s.p)
    normal=norm(s.n) if np.linalg.norm(s.n)>.1 else s.dnormal
    n=normal if dot(normal,v)>0 else -normal
    return p,x,z,v,n

def air_old(s):
    p,x,z,v,n=common(s)
    nosun=no_direct_sun()
    l=g.sun[:3];nl=0. if (nosun and not at_night()) else sat(dot(n,l))
    sunMask=1.;vis=0.
    if not nosun:
        sunMask=fuselage_sun(s.p,n,nl)
        vis=sunMask*(1.-.96*g.atmosphere[2])*sun_visibility(g.origin+s.p)
        if g.optics[0]>.5: vis*=town_sun(s.p+g.origin,0.)
        else: vis*=district_shadow(s.p)
    evening=(1.-smoothstep(.16,.58,l[1]))*(1.-.74*sat(g.climate[0]))
    r=reflect(-v,n);nv=sat(dot(n,v))
    if s.part>=20.:
        base=s.paint[:3]*s.paint[:3]
        if s.paint[3]>2.5: return tonemap(s.paint[:3]*1.6)
        metal=s.paint[3]>.5;lens=s.paint[3]>1.5
        hemi=.32+.20*n[1]
        key=mix(V(1.1,.61,.32),V(1.19,1.11,1.),g.sun[3])
        fresnel=pw(1.-nv,4.)
        spec=pw(sat(dot(r,l)),sel(28.,95.,metal))*vis
        c=base*(late_fill()*V(.76,.88,1.)*hemi+key*nl*vis)+key*spec*sel(.11,.5,metal)
        c=c+V(.53,.72,.94)*sat(r[1]+.2)*(fresnel*.14+sel(.008,.071,lens))
        if at_night(): c=base*V(.022,.034,.065)*hemi+V(.01,.019,.032)*fresnel
        return tonemap(c)
    pw_=s.paint[3]
    alloy=abs(pw_-2.)<.35;glass=s.part==2.;panel=s.part==0. and pw_<2.5;enamel=pw_<1.5
    rubber=abs(pw_-7.)<.35;aft=s.part in (9.,14.)
    metal=sel(sel(0.,.33,enamel),.865,alloy)
    c=pw(np.maximum(s.paint[:3],.001),1.78)
    fin=p[1]>.84 and x>1.6;wing=p[1]<.44 and x>2.15
    u=x-1.33;chord=4.52-u*.17-z;port=sel(x+p[1]*.36,p[1],fin)
    uv=V((u+.17*z)*1.046,chord*1.03) if wing else V(port*1.56,z*.761-.17*port)
    aa=np.maximum(.001,fwidth_uv(uv))
    detail=1.-smoothstep(.042,.178,max(aa[0],aa[1]))
    seam=max(band(uv[0],.0027,aa[0]),band(uv[1],.0033,aa[1]))
    bevel=max(band(uv[0]-.005,.0025,aa[0]),band(uv[1]-.006,.0035,aa[1]))
    pitch=uv[1]*10.
    rivets=band(uv[0]-.024,.007,aa[0])*band(pitch,.064,aa[1]*10.)
    grain=noise(np.floor(uv)*.41)
    variation=noise(V(uv[0]*96.,uv[1]*13.))
    chrome=0.
    if panel:
        bright=c[0]>.25 and c[2]>.2
        if bright and wing:
            stripe=z-1.62-(x-4.)*.635
            if abs(stripe)<.47: c=V(.012,.041,.085)
            if abs(stripe-.065)<.085 or abs(stripe-.68)<.048 or x>7.63: c=V(.973,.236,.015)
            if abs(stripe+.527)<.016 or abs(x-7.449)<.027: chrome=.72
        if fin:
            stripe=p[1]+.206*z
            if stripe>2.48: c=V(.012,.032,.069)
            if abs(stripe-3.74)<.163 or p[1]>3.13: c=V(1.,.28,.018)
            if abs(stripe-3.48)<.044: c=V(.92,.89,.84)
            hinge=abs(z-4.59-.317*p[1])
            c=c*(1.-.68*(1.-smoothstep(.006,.012+aa[1],hinge))*detail)
        if bright and not wing and not fin:
            c=c*V(.845,.923,.972)
            copper=1.-smoothstep(.026,.032+aa[1],abs(x-.812+.073*z))
            ea=smoothstep(2.32,3.25,z)*(1.-smoothstep(5.3,6.09,z))
            c=mix(c,V(.836,.231,.055),copper*ea)
        c=mix(c,V(.31,.36,.408),chrome)
        c=c*(1.+.105*(grain-.5)+(.156*bevel-.474*seam-.504*rivets)*detail)
    silver=alloy and s.part==1. and z<6.51
    if silver: c=c*mix(V(.893,.957,1.08),V(1.047,.98,.919),grain)
    polish=sat(metal+chrome)
    satin=sel(.362,.309-.081*sat(c[1]),silver)
    rough=sel(sel(sel(.31,satin,alloy)+.094*(grain-.5)+.092*(variation-.5)*detail,.812,rubber),.143,glass)
    env=mix(V(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r[1]))
    drift=marine_drift()*.00038
    distant=.39*noise(V(r[0],r[2])*4.12-drift)+.14*noise(V(r[0],r[2])*11.4-drift*2.76)
    env=env+smoothstep(.21,.464,distant)*sat(r[1]*12.)*.39
    env=env+V(.43,.482,.53)*math.exp(-abs(r[1]-.044)*18.)
    f0=mix(V(.044,.044,.044),c,polish)
    fs=f0+(1.-f0)*pw(1.-nv,5.)
    skyReach=sat(n[1]*.57+.5)
    occluded=(1.-sunMask)*smoothstep(.018,.161,nl)
    fill=late_fill()*(.087+.246*skyReach)*V(.76,.88,1.)*(1.-.31*evening)*(1.-.29*occluded)
    key=sunColor()*nl*vis*(1.04+1.12*evening)
    sunLobe=sat(dot(r,l));blocked=1.-vis
    env=np.maximum(0.,env-sunColor()*blocked*(.454*pw(sunLobe,23.)+.81*pw(sunLobe,162.)+1.02*pw(sunLobe,920.)))
    env=env*(1.-.38*occluded)*(1.-.27*evening)
    color=c*(fill+key)*(1.-polish*.69)
    color=color+env*fs*(.94-.36*rough)
    color=color+np.minimum(brdf_old(n,v,l,rough,f0),3.8)*sunColor()*nl*vis*1.71
    if enamel or alloy:
        coat=.048+.332*pw(1.-nv,3.);clear=pw(sat(dot(r,l)),249.)
        color=color+coat*(env*.78+sunColor()*vis*clear*4.1)
    if aft and enamel:
        fold=abs(x-.925);joint=z+.722*fold-.278*smoothstep(.398,.493,fold)
        color=color*(1.-.42*smoothstep(5.85,6.34,joint))
        jm=1.-smoothstep(.001,.008+aa[0],abs(joint-6.177))
        hw=1.-smoothstep(.005,.015+aa[0],math.hypot(joint-6.137,fract(fold*8.45+.28)*.119-.06))
        color=color*(1.-(.24*jm+.32*hw)*detail*smoothstep(.17,.28,x))
        color=color*(1.-.27*max(band(z*.938,.0038,aa[1]),band((x-.16*z)*1.13,.003,aa[0]))*detail)
    if aft and alloy:
        gm=1.-smoothstep(.006,.037,aa[0]+aa[1])
        brush=1.+gm*(.37*(noise(V(x*81.,z*8.))-.5)+.134*(noise(V(x*33.,z*19.))-.5))
        broad=.16+.37*skyReach+.23*sat(r[1])+.11*pw(1.-nv,2.)
        bandSky=pw(sat(1.-abs(r[1]-.15)),8.)
        bl=(.027+.21*bandSky)*(.18+.82*skyReach)
        ss=1.-.24*(1.-smoothstep(.017,.093,abs(x-.925)))
        bw=.83+.17*noise(V(x*5.,z*11.))
        soot=1.-.31*smoothstep(6.21,7.09,z)
        skyLight=mix(V(.79,.84,.94),V(1.,.97,.89),skyReach)
        sm=c*brush*soot*bw*(broad*skyLight+key*.38)
        color=sm+(bl*skyLight+np.minimum(.42,color)*.16)*smoothstep(.03,.19,c[1])
        color=color*ss
        if s.part==9.:
            folded=abs(x-.925);border=abs(z+.46*folded-7.161)
            wear=1.-smoothstep(.01,.13,border)
            darken=mix(V(.75,.69,.63),V(1,1,1),smoothstep(.08,.28,border))
            color=color*darken+.105*wear*sat(nl+.18)*smoothstep(.052,.14,c[1])
        if p[1]<0.: color=color*.49
        if s.part==14. and x<.23:
            groove=1.-smoothstep(.004,.016+aa[0],abs(x-.059)); color=color*(1.-.49*groove*detail)
    if glass:
        tint=mix(V(.009,.026,.045),V(.126,.086,.044),pw(1.-nv,1.6))
        color=tint+env*(.13+.26*pw(1.-nv,2.))+V(.95,.56,.22)*vis*pw(sat(dot(r,l)),356.)
    if at_night():
        coat=.024+.033*polish+.084*pw(1.-nv,3.)
        refl=night_air_reflection(s.p+g.origin,n,r,min(.94,rough+.27))
        hb=math.exp(-abs(r[1]-.14)*22.)*polish*skyReach
        sk=sat(dot(n,norm(V(-.68,.76,.14))))
        diffuse=.042+.33*pw(skyReach,4.)+.67*pw(sk,3.)
        finish=mix(c,np.full(3,dot(c,V(.21,.72,.07))),.38)
        color=finish*V(.021,.026,.034)*diffuse+coat*refl/(1.+5.*refl)+V(.025,.028,.034)*hb
        if x>3.8:
            tip=V(x-7.956,p[1]+.105,z-1.94)
            nav=V(.002,1.,.19) if p[0]>0 else V(1.,.007,.002)
            strip=V(max(0.,abs(x-5.805)-1.355),p[1]-.08+.051*(x-4.5),z-1.70)
            color=color+nav*.115*math.exp(-dot(tip,tip)*5.)+V(.001,.012,.014)*math.exp(-dot(strip,strip)*12.)
        if z>5.8 and x<2.4:
            hot=V(x-.925,p[1],z-7.09); color=color+V(.055,.012,.002)*math.exp(-dot(hot,hot)*1.63)*g.power[2]
        if abs(pw_-10.)<.2: color=s.paint[:3]*.21
        if abs(pw_-11.)<.2: color=s.paint[:3]*2.3
        if abs(pw_-4.)<.2: color=3.7*c
    return tail(s,color,c,fill,key,x,z,p,glass,v,at_night())

def tail(s,color,c,fill,key,x,z,p,glass,v,night):
    pw_=s.paint[3]
    if (not night and abs(pw_-4.)<.2) or abs(pw_-6.)<.2: color=color+c*(2.+3.*pw(max(0.,math.sin(g.eye_w*6.28)),20.))
    if s.part==9. and (pw_==9. or pw_==12.):
        heat=g.power[2];local=V(x-.925,p[1])
        bar=abs(local[1]+.019*math.sin(local[0]*6.+g.eye_w*4.))
        hot=(1.-smoothstep(.02,.26,bar))*(1.-.56*smoothstep(.32,.65,abs(local[0])))
        ns=noise(local*V(17.,4.)+g.eye_w*V(.7,8.))
        inner=pw_==9.
        ramp=mix(V(1.,.05,.008),V(1.,.42,.081),hot)
        sf=1.-.9*smoothstep(.49,.706,abs(local[0]))
        gain=sel(.01+.058*hot,.036+2.16*hot*hot,inner)*(.56+.65*ns)
        glint=1.-smoothstep(.13,.225,bar)
        refl=c*(fill+key*.07+.09)*sel(.47+glint*.85,.28,inner)
        ember=smoothstep(.10,.32,bar)*(.69+.31*ns)
        line=1.-smoothstep(.19,.46,abs(local[0]))
        color=(color*.14 if night else refl)+ramp*heat*gain*sf
        if not inner:
            depth=z+.17*abs(local[0])+.032*(ns-.5)
            recess=1.-smoothstep(.49,.73,abs(local[0]));rail=1.-smoothstep(.18,.23,bar)
            he=1.-smoothstep(6.51,6.96,depth);tc=math.exp(-sq((depth-6.65)*10.1))*recess
            cc=mix(V(.74,.026,.005),V(1.,.243,.014),tc)
            color=color+heat*cc*ember*(he*.33+tc*sel(1.63,.62,night))*(.76+line*.5)
            color=color+heat*rail*he*V(.51,.097,.008)*(.54+ns)*sf
    if max(g.aero0,g.pulse)>.007:
        m=mist_volume(-v,0,0); color=mix(color,m.color[:3],m.color[3])
    if not at_night() and (abs(pw_-10.)<.2 or abs(pw_-11.)<.2): return 'discard'
    if g.seat_w>.5 and g.origin_w<.5 and (glass or (x<1.12 and z>-5.73 and z<-1.43)): return 'discard'
    return tonemap(color)

def air_new(s):
    p,x,z,v,n=common(s)
    night=at_night();nosun=no_direct_sun()
    l=g.sun[:3];nl=0. if (nosun and not night) else sat(dot(n,l))
    sunMask=1.;vis=0.
    if not nosun:
        sunMask=fuselage_sun(s.p,n,nl)
        vis=sunMask*(1.-.96*g.atmosphere[2])*sun_visibility(g.origin+s.p)
        if g.optics[0]>.5: vis*=town_sun(s.p+g.origin,0.)
        else: vis*=district_shadow(s.p)
    r=reflect(-v,n);nv=sat(dot(n,v))
    om=1.-nv;om2=om*om;om3=om2*om
    sunLog=log2(sat(dot(r,l)))
    if s.part>=20.:
        if s.paint[3]>2.5: return tonemap(s.paint[:3]*1.6)
        base=s.paint[:3]*s.paint[:3];hemi=.32+.20*n[1];fresnel=om2*om2
        if night: return tonemap(base*V(.022,.034,.065)*hemi+V(.01,.019,.032)*fresnel)
        metal=s.paint[3]>.5;lens=s.paint[3]>1.5
        key=mix(V(1.1,.61,.32),V(1.19,1.11,1.),g.sun[3])
        spec=lobe(sunLog,sel(28.,95.,metal))*vis
        c=base*(late_fill()*V(.76,.88,1.)*hemi+key*nl*vis)+key*spec*sel(.11,.5,metal)
        c=c+V(.53,.72,.94)*sat(r[1]+.2)*(fresnel*.14+sel(.008,.071,lens))
        return tonemap(c)
    pw_=s.paint[3]
    alloy=abs(pw_-2.)<.35;glass=s.part==2.;panel=s.part==0. and pw_<2.5;enamel=pw_<1.5
    rubber=abs(pw_-7.)<.35;aft=s.part in (9.,14.)
    exhaust=s.part==9. and (pw_==9. or pw_==12.)
    metal=sel(sel(0.,.33,enamel),.865,alloy)
    c=pw(np.maximum(s.paint[:3],.001),1.78)
    fin=p[1]>.84 and x>1.6;wing=p[1]<.44 and x>2.15
    u=x-1.33;chord=4.52-u*.17-z;port=sel(x+p[1]*.36,p[1],fin)
    uv=V((u+.17*z)*1.046,chord*1.03) if wing else V(port*1.56,z*.761-.17*port)
    aa=np.maximum(.001,fwidth_uv(uv))
    detail=1.-smoothstep(.042,.178,max(aa[0],aa[1]))
    grain=noise(np.floor(uv)*.41)
    chrome=0.
    if panel:
        bright=c[0]>.25 and c[2]>.2
        if bright and wing:
            stripe=z-1.62-(x-4.)*.635
            if abs(stripe)<.47: c=V(.012,.041,.085)
            if abs(stripe-.065)<.085 or abs(stripe-.68)<.048 or x>7.63: c=V(.973,.236,.015)
            if abs(stripe+.527)<.016 or abs(x-7.449)<.027: chrome=.72
        if fin:
            stripe=p[1]+.206*z
            if stripe>2.48: c=V(.012,.032,.069)
            if abs(stripe-3.74)<.163 or p[1]>3.13: c=V(1.,.28,.018)
            if abs(stripe-3.48)<.044: c=V(.92,.89,.84)
            hinge=abs(z-4.59-.317*p[1])
            c=c*(1.-.68*(1.-smoothstep(.006,.012+aa[1],hinge))*detail)
        if bright and not wing and not fin:
            c=c*V(.845,.923,.972)
            copper=1.-smoothstep(.026,.032+aa[1],abs(x-.812+.073*z))
            ea=smoothstep(2.32,3.25,z)*(1.-smoothstep(5.3,6.09,z))
            c=mix(c,V(.836,.231,.055),copper*ea)
        c=mix(c,V(.31,.36,.408),chrome)
        seam=max(band(uv[0],.0027,aa[0]),band(uv[1],.0033,aa[1]))
        bevel=max(band(uv[0]-.005,.0025,aa[0]),band(uv[1]-.006,.0035,aa[1]))
        rivets=band(uv[0]-.024,.007,aa[0])*band(uv[1]*10.,.064,aa[1]*10.)
        c=c*(1.+.105*(grain-.5)+(.156*bevel-.474*seam-.504*rivets)*detail)
    silver=alloy and s.part==1. and z<6.51
    if silver: c=c*mix(V(.893,.957,1.08),V(1.047,.98,.919),grain)
    polish=sat(metal+chrome)
    rough=.143
    if not glass:
        rough=.812
        if not rubber:
            satin=sel(.362,.309-.081*sat(c[1]),silver)
            variation=noise(V(uv[0]*96.,uv[1]*13.))
            rough=sel(.31,satin,alloy)+.094*(grain-.5)+.092*(variation-.5)*detail
    skyReach=sat(n[1]*.57+.5)
    color=V(0,0,0);fill=V(0,0,0);key=V(0,0,0)
    if night:
        coat=.024+.033*polish+.084*om3
        refl=night_air_reflection(s.p+g.origin,n,r,min(.94,rough+.27))
        hb=math.exp(-abs(r[1]-.14)*22.)*polish*skyReach
        sk=sat(dot(n,norm(V(-.68,.76,.14))))
        r2=skyReach*skyReach
        diffuse=.042+.33*r2*r2+.67*sk*sk*sk
        finish=mix(c,np.full(3,dot(c,V(.21,.72,.07))),.38)
        color=finish*V(.021,.026,.034)*diffuse+coat*refl/(1.+5.*refl)+V(.025,.028,.034)*hb
        if x>3.8:
            tip=V(x-7.956,p[1]+.105,z-1.94)
            nav=V(.002,1.,.19) if p[0]>0 else V(1.,.007,.002)
            strip=V(max(0.,abs(x-5.805)-1.355),p[1]-.08+.051*(x-4.5),z-1.70)
            color=color+nav*.115*math.exp(-dot(tip,tip)*5.)+V(.001,.012,.014)*math.exp(-dot(strip,strip)*12.)
        if z>5.8 and x<2.4:
            hot=V(x-.925,p[1],z-7.09); color=color+V(.055,.012,.002)*math.exp(-dot(hot,hot)*1.63)*g.power[2]
        if abs(pw_-10.)<.2: color=s.paint[:3]*.21
        if abs(pw_-11.)<.2: color=s.paint[:3]*2.3
        if abs(pw_-4.)<.2: color=3.7*c
    else:
        sun=sunColor()
        evening=(1.-smoothstep(.16,.58,l[1]))*(1.-.74*sat(g.climate[0]))
        occluded=(1.-sunMask)*smoothstep(.018,.161,nl)
        fill=late_fill()*(.087+.246*skyReach)*V(.76,.88,1.)*(1.-.31*evening)*(1.-.29*occluded)
        key=sun*nl*vis*(1.04+1.12*evening)
        if not exhaust:
            env=mix(V(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r[1]))
            drift=marine_drift()*.00038
            distant=.39*noise(V(r[0],r[2])*4.12-drift)+.14*noise(V(r[0],r[2])*11.4-drift*2.76)
            env=env+smoothstep(.21,.464,distant)*sat(r[1]*12.)*.39
            env=env+V(.43,.482,.53)*math.exp(-abs(r[1]-.044)*18.)
            blocked=1.-vis
            env=np.maximum(0.,env-sun*blocked*(.454*lobe(sunLog,23.)+.81*lobe(sunLog,162.)+1.02*lobe(sunLog,920.)))
            env=env*(1.-.38*occluded)*(1.-.27*evening)
            if glass:
                tint=mix(V(.009,.026,.045),V(.126,.086,.044),pw(om,1.6))
                color=tint+env*(.13+.26*om2)+V(.95,.56,.22)*vis*lobe(sunLog,356.)
            else:
                f0=mix(V(.044,.044,.044),c,polish)
                fs=f0+(1.-f0)*(om2*om3)
                color=c*(fill+key)*(1.-polish*.69)
                color=color+env*fs*(.94-.36*rough)
                if vis>0. and nl>0.:
                    color=color+np.minimum(brdf_new(n,v,l,rough,f0),3.8)*sun*nl*vis*1.71
                if enamel or alloy:
                    coat=.048+.332*om3
                    color=color+coat*(env*.78+sun*vis*lobe(sunLog,249.)*4.1)
                if aft and enamel:
                    fold=abs(x-.925);joint=z+.722*fold-.278*smoothstep(.398,.493,fold)
                    color=color*(1.-.42*smoothstep(5.85,6.34,joint))
                    jm=1.-smoothstep(.001,.008+aa[0],abs(joint-6.177))
                    hw=1.-smoothstep(.005,.015+aa[0],math.hypot(joint-6.137,fract(fold*8.45+.28)*.119-.06))
                    color=color*(1.-(.24*jm+.32*hw)*detail*smoothstep(.17,.28,x))
                    color=color*(1.-.27*max(band(z*.938,.0038,aa[1]),band((x-.16*z)*1.13,.003,aa[0]))*detail)
                if aft and alloy:
                    gm=1.-smoothstep(.006,.037,aa[0]+aa[1])
                    brush=1.+gm*(.37*(noise(V(x*81.,z*8.))-.5)+.134*(noise(V(x*33.,z*19.))-.5))
                    broad=.16+.37*skyReach+.23*sat(r[1])+.11*om2
                    bb=sat(1.-abs(r[1]-.15));b2=bb*bb;b4=b2*b2
                    bl=(.027+.21*b4*b4)*(.18+.82*skyReach)
                    ss=1.-.24*(1.-smoothstep(.017,.093,abs(x-.925)))
                    bw=.83+.17*noise(V(x*5.,z*11.))
                    soot=1.-.31*smoothstep(6.21,7.09,z)
                    skyLight=mix(V(.79,.84,.94),V(1.,.97,.89),skyReach)
                    sm=c*brush*soot*bw*(broad*skyLight+key*.38)
                    color=sm+(bl*skyLight+np.minimum(.42,color)*.16)*smoothstep(.03,.19,c[1])
                    color=color*ss
                    if s.part==9.:
                        border=abs(z+.46*abs(x-.925)-7.161)
                        wear=1.-smoothstep(.01,.13,border)
                        darken=mix(V(.75,.69,.63),V(1,1,1),smoothstep(.08,.28,border))
                        color=color*darken+.105*wear*sat(nl+.18)*smoothstep(.052,.14,c[1])
                    if p[1]<0.: color=color*.49
                    if s.part==14. and x<.23:
                        groove=1.-smoothstep(.004,.016+aa[0],abs(x-.059)); color=color*(1.-.49*groove*detail)
    return tail(s,color,c,fill,key,x,z,p,glass,v,night)

def canopy_old(s):
    v=norm(g.eye-s.p);n=norm(s.n);nv=dot(n,v)
    if nv<=0: return 'discard'
    grazing=pw(1.-nv,3.);r=reflect(-v,n)
    if at_night():
        refl=night_air_reflection(s.p+g.origin,n,r,0.)
        sky=skyBase(r)*smoothstep(-.09,.20,r[1])
        moon=pw(sat(dot(r,MOON)),510.)*moon_strength()
        sheen=V(.042,.052,.069)*math.exp(-abs(r[1]-.18)*32.)*sat(n[1])
        coat=refl+sky+sheen+V(.54,.74,1.)*moon
        hl=smoothstep(.027,.41,coat.max())
        return np.append(tonemap(coat),.37+.42*grazing+.18*hl)
    land=V(.042,.086,.101);sky=mix(land,skyBase(r),smoothstep(-.12,.09,r[1]))
    light=0. if (at_night() or no_direct_sun()) else sat(dot(r,g.sun[:3]))
    haze=pw(light,37.)*.076+pw(light,470.)*1.83
    coat=mix(V(.011,.041,.065),V(.21,.108,.045),grazing)*sel(1.,.076,at_night())
    through=refract(-v,n,.667)
    tint=V(.49,.81,.913)*mix(horizon(),skyBase(through),smoothstep(.02,.6,through[1]))
    edge=pw(1.-nv,5.)
    film=mix(V(.79,.963,1.08),V(1.09,.886,.715),smoothstep(.24,.86,1.-nv))
    cloud=fbm(V(r[0],r[2])*2.8+r[1]*4.-marine_drift()*.00038)
    polish=sky*(.14+.31*grazing+.24*edge)+sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r[1]*4.))
    sheen=.212+.426*grazing+.284*edge+.293*smoothstep(.82,.999,light)
    return np.append(tonemap(coat+polish*film+tint*.052*(1.-edge)),sat(sheen))

def canopy_new(s):
    v=norm(g.eye-s.p);n=norm(s.n);nv=dot(n,v)
    if nv<=0: return 'discard'
    om=1.-nv;om2=om*om;grazing=om2*om;r=reflect(-v,n)
    if at_night():
        refl=night_air_reflection(s.p+g.origin,n,r,0.)
        sky=skyBase(r)*smoothstep(-.09,.20,r[1])
        moon=pw(sat(dot(r,MOON)),510.)*moon_strength()
        sheen=V(.042,.052,.069)*math.exp(-abs(r[1]-.18)*32.)*sat(n[1])
        coat=refl+sky+sheen+V(.54,.74,1.)*moon
        hl=smoothstep(.027,.41,coat.max())
        return np.append(tonemap(coat),.37+.42*grazing+.18*hl)
    land=V(.042,.086,.101);sky=mix(land,skyBase(r),smoothstep(-.12,.09,r[1]))
    nosun=no_direct_sun()
    light=0. if nosun else sat(dot(r,g.sun[:3]))
    coat=mix(V(.011,.041,.065),V(.21,.108,.045),grazing)
    through=refract(-v,n,.667)
    tint=V(.49,.81,.913)*mix(horizon(),skyBase(through),smoothstep(.02,.6,through[1]))
    edge=om2*om2*om
    film=mix(V(.79,.963,1.08),V(1.09,.886,.715),smoothstep(.24,.86,om))
    solar=V(0,0,0)
    if not nosun:
        lg=log2(light)
        haze=lobe(lg,37.)*.076+lobe(lg,470.)*1.83
        cloud=fbm(V(r[0],r[2])*2.8+r[1]*4.-marine_drift()*.00038)
        solar=sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r[1]*4.))
    polish=sky*(.14+.31*grazing+.24*edge)+solar
    sheen=.212+.426*grazing+.284*edge+.293*smoothstep(.82,.999,light)
    return np.append(tonemap(coat+polish*film+tint*.052*(1.-edge)),sat(sheen))

class S: pass
def rnd_unit(rng): return norm(V(*rng.normal(size=3)))
def run(N,seed):
    rng=np.random.default_rng(seed); worst=0.; counts={}
    periods=[('day',.9,False),('dusk',.3,False),('twilight',0.,True),('night',0.,False)]
    for i in range(N):
        name,sw,ss=periods[i%4]
        sundir=rnd_unit(rng); 
        if name=='day': sundir[1]=abs(sundir[1])
        g.sun=np.append(sundir,sw);g.sunsetflag=ss
        g.climate=V(rng.uniform(0,2),0,0,0);g.atmosphere=V(0,rng.uniform(0,1),rng.uniform(0,.5),0)
        g.optics=V(rng.choice([0.,1.]),0,0,0);g.origin=V(*rng.normal(size=3)*100);g.eye=V(*rng.normal(size=3)*20)
        g.power=V(0,0,rng.uniform(0,1),0);g.eye_w=rng.uniform(0,10)
        g.aero0=rng.choice([0.,.01]);g.pulse=0.;g.seat_w=rng.choice([0.,1.]);g.origin_w=rng.choice([0.,1.])
        g.fs=rng.choice([0.,1.,rng.uniform()]);g.sv=rng.choice([0.,1.,rng.uniform()]);g.ts=rng.uniform();g.ds=rng.choice([1.,rng.uniform()])
        s=S();s.p=V(*rng.normal(size=3)*5)
        s.n=rnd_unit(rng) if rng.uniform()<.9 else V(0,0,0)
        s.dnormal=rnd_unit(rng)
        s.local=V(rng.uniform(-8.5,8.5),rng.uniform(-1,3.5),rng.uniform(-6,7.5))
        s.part=float(rng.choice([0,1,2,9,14,15,0,0,20,21,4]))
        s.paint=np.append(rng.uniform(0,1,3),float(rng.choice([0.,.3,1.,1.2,2.,2.1,3.,4.,6.,7.,9.,10.,11.,12.,rng.uniform(0,3)])))
        if s.part==2. and rng.uniform()<.5: s.paint[3]=.5
        for fn,(a,b) in (('air',(air_old,air_new)),('canopy',(canopy_old,canopy_new))):
            o=a(s);nn=b(s)
            if isinstance(o,str) or isinstance(nn,str):
                assert o==nn,(fn,name,o,nn,i); counts[fn+':discard']=counts.get(fn+':discard',0)+1; continue
            if np.any(np.isnan(o)):
                counts[fn+':nan_old']=counts.get(fn+':nan_old',0)+1; continue
            d=float(np.max(np.abs(o-nn))); worst=max(worst,d)
            if d>2e-6: print('MISMATCH',fn,name,i,s.part,s.paint,o,nn); sys.exit(1)
            counts[fn+':'+name]=counts.get(fn+':'+name,0)+1
    return worst,counts
w,c=run(int(sys.argv[1]) if len(sys.argv)>1 else 40000, 211)
print('max |old-new| over tonemapped RGBA:',w); print(sorted(c.items()))
