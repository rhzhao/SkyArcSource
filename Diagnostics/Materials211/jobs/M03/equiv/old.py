SNOW_BASE=F(1600.)
SNOW_BAND=F(160.)
SNOW_MARGIN=F(100.)
SNOW_START=SNOW_BASE-SNOW_BAND-SNOW_MARGIN
def crags(p, foot):
    pass
    t=vec2f(F(.77)*p.x-F(.64)*p.z,F(.81)*p.y+F(.17)*p.x+F(.072)*p.z)
    warp=noise(p.xz*F(.011)+vec2f(p.y*F(.004)))-F(.5)
    q=t+vec2f(warp*F(14.),F(5.)*warp)
    fault=noise3(p*vec3f(F(.017),F(.016),F(.013)))
    joint=F(.54)*noise(q*vec2f(F(.053),F(.014)))+F(.46)*fault
    gully=abs_(joint-F(.44))
    fold=abs_(noise(vec2f(q.x*F(.021)+joint*F(.58),q.y*F(.087)+warp))-F(.49))
    scree=noise3(p*F(.098)+vec3f(warp))
    grain=noise3(p*vec3f(F(.67),F(.88),F(.59)))
    cut=smoothstep(F(.014),F(.108),gully)
    stone=F(.72)+F(.34)*cut+F(.63)*(scree-F(.5))+F(.5)*(fold-F(.21))
    bands=noise(vec2f(F(.096)*q.x,F(.37)*q.y+F(1.18)*scree))
    fine=F(1.)+(F(1.)-smoothstep(F(.7),F(6.),foot))*(F(.59)*(bands-F(.5))+F(.34)*(grain-F(.5)))
    bedrock=p.y+F(.26)*p.x-F(.11)*p.z+F(75.)*noise3(p*F(.0037))+F(13.)*fault
    layers=noise(vec2f(F(.049)*bedrock,F(.007)*q.x+fault*F(.25)))
    splits=abs_(noise(vec2f(q.x*F(.043)+warp,F(.005)*p.y))-F(.49))
    patina=mix(vec3f(F(.087),F(.105),F(.126)),vec3f(F(.231),F(.204),F(.18)),smoothstep(F(.14),F(.86),F(.37)*layers+F(.41)*joint+F(.22)*fault))
    ledge=F(1.)-smoothstep(F(.03),F(.12),abs_(layers-F(.48)))
    return patina*stone*fine*(F(.72)+F(.33)*smoothstep(F(.012),F(.095),splits)+F(.10)*ledge)
def snow_coverage(xz, height):
    pass
    if height<=SNOW_START:
        pass
        return F(0.)
    if height>=SNOW_BASE+SNOW_BAND+SNOW_MARGIN:
        pass
        return F(1.)
    mountain=noise(xz/F(815.))
    bowl=noise(xz/F(173.)+vec2f(F(17.),-F(9.)))
    drift=noise(xz/F(39.)+vec2f(-F(4.),F(56.)))
    offset=SNOW_MARGIN*clamp(F(3.1)*(F(.58)*mountain+F(.28)*bowl+F(.14)*drift-F(.5)),-F(1.),F(1.))
    return smoothstep(-SNOW_BAND,SNOW_BAND,height-SNOW_BASE-offset)
def snowpack(p, n, variation):
    pass
    fold=noise3(p*F(.036)+variation)
    drifts=noise(p.xz*F(.015)+vec2f(p.y*F(.026)))
    flake=noise3(p*vec3f(F(.17),F(.09),F(.18)))
    ice=mix(vec3f(F(.407),F(.524),F(.642)),vec3f(F(.855),F(.88),F(.91)),smoothstep(F(.21),F(.77),fold*F(.63)+drifts*F(.37)))
    relief=F(1.)-F(.34)*(F(1.)-smoothstep(F(.10),F(.62),n.y))*(F(.46)+F(.54)*fold)
    return vec4f(ice*relief*(F(.94)+F(.14)*flake),snow_coverage(p.xz,p.y))
def resort_sand(base, p, n):
    pass
    if p.x< -F(805.)  or  p.x>F(429.)  or  p.z< -F(2410.)  or  p.z> -F(1210.)  or  p.y>F(6.8):
        pass
        return base
    drift=noise(p.xz*F(.043))
    r=noise(p.xz*F(.121))
    shelf=(F(1.)-smoothstep(F(3.),F(5.85),p.y+F(1.33)*(drift-F(.5))+F(.64)*(r-F(.5)))) *smoothstep(F(.924),F(.991),n.y)*smoothstep(-F(.42),F(.36),p.y)
    sand=vec3f(F(.74),F(.56),F(.33))*(F(.77)+F(.23)*drift+F(.18)*r)*(F(.52)+F(.48)*smoothstep(F(.26),F(1.95),p.y))
    return mix(base,sand,shelf)
def ridge_color(p, n):
    pass
    v=noise((p.xz+vec2f(p.y*F(.16),p.y*F(.10)))*F(.015))
    c=noise(p.xz*F(.0024))
    rock=smoothstep(F(.166),F(.51),F(1.)-n.y+F(.163)*v)
    grass=mix(vec3f(F(.082),F(.123),F(.051)),vec3f(F(.011),F(.056),F(.033)),smoothstep(F(.39),F(.66),F(.4)*v+F(.6)*c))
    scale=length(p-g.origin.xyz-g.eye.xyz)*F(.0013)
    clump=noise(p.xz*F(.049)+vec2f(c,F(.08)*p.y))
    trees=mix(F(.87)+F(.29)*c,F(.49)+F(.92)*clump,smoothstep(F(.09),F(.38),v)*(F(1.)-smoothstep(F(700.),F(1120.),p.y)))
    ridge=mix(grass*trees,crags(p,scale)*(F(.65)+F(.48)*v+F(.31)*c),rock)
    stone=ridge
    if p.y>SNOW_START:
        pass
        snow=snowpack(p,n,v)
        stone=mix(ridge,snow.rgb,snow.a)
    return resort_sand(mix(vec3f(F(.50),F(.376),F(.198)),stone,smoothstep(F(.55),F(5.8),p.y+F(2.)*c)),p,n)
def rock_face(p, n, fp):
    pass
    alpine=smoothstep(F(540.),F(1600.),p.y)*smoothstep(F(.018),F(.31),F(1.)-n.y)
    if alpine<F(.01)  or  fp>F(15.):
        pass
        return n
    joint=vec3f(F(.684),F(.323),-F(.655))
    fault=vec3f(-F(.269),F(.522),-F(.796))
    v=vec2f(dot(joint,p),dot(fault,p))
    bend=noise3(p*F(.009))-F(.5)
    edge=vec2f(noise(v*vec2f(F(.048),F(.019))+bend*F(1.8)), noise(rotate(v,F(.81))*vec2f(F(.021),F(.064))-bend*F(1.4)))-F(.5)
    chisel=joint*edge.x+fault*edge.y
    return normalize(n+(chisel-n*dot(n,chisel))*(F(.33)*alpine*(F(1.)-smoothstep(F(2.),F(15.),fp))))
def night_rock(p, n, eye):
    pass
    rock=ridge_color(p,n)
    snow=snow_coverage(p.xz,p.y)
    base=rock*vec3f(F(.011),F(.021),F(.043))*(F(.7)+F(.3)*n.y)
    if snow<=F(0.):
        pass
        return base
    amount=sat(dot(n,MOON))*moon_strength()*snow
    facets=noise3(p*F(.021))
    ice=pow(sat(dot(reflect(-eye,n),MOON)),F(49.))*smoothstep(F(.29),F(.77),facets)
    ambient=rock*vec3f(F(.012),F(.028),F(.064))*(F(.7)+F(.3)*n.y)
    lit=base+vec3f(F(.57),F(.74),F(1.))*amount*(rock*(F(.048)+F(.073)*facets)+F(.23)*ice)
    return mix(lit,ambient,F(.5)*snow)
def hills(s):
    pass
    n=normalize(s.n)
    p=s.local
    q=p.xz-g.pavement[0].xy
    airport=abs_(q.x+F(150.))<F(710.)  and  abs_(q.y)<F(2210.)  and  p.y>F(20.)
    footprint=max_(F(.01),length(fwidth(s.local)))
    if at_night():
        pass
        if airport  or  all_(abs_(p.xz-vec2f(F(2496.),-F(3072.)))<vec2f(F(2048.),F(2560.))):
            pass
            return tonemap(fog(night_scene(s,p,n,footprint),s.p))
        return tonemap(fog(night_rock(p,n,normalize(g.eye.xyz-s.p)),s.p))
    rock=city_floor(ridge_color(p,n),p,footprint)
    if airport:
        pass
        rock=runway(rock,q,F(.5),length(s.p-g.eye.xyz),footprint)
    nosun=no_direct_sun()
    direct=F(0.)
    cloud=F(1.)
    if  not nosun:
        pass
        direct=sat(dot(n,g.sun.xyz))*(F(1.)-F(.97)*s.paint.w)
        cloud=F(1.)-F(.52)*smoothstep(F(.42),F(.72),noise((p.xz+g.sun.xz*(F(2600.)-p.y)/max_(F(.02),g.sun.y))*F(.0005)))
    dusk=twilight()
    lit=rock*(F(1.)-s.paint.w*F(.2))*(sunColor()*(direct*(F(1.19)+F(.64)*dusk)*cloud)+late_fill()*vec3f(F(.184),F(.225),F(.266))*(F(.67)+F(.33)*n.y)*(F(1.)-dusk*select(F(.51)-F(.31)*direct,F(.24),nosun)))
    return tonemap(fog(lit,s.p))
def terrain_block(s,p,n,dist,footprint,airport,runway_q,light,vis,c):
    exposed=F(1.)
    v=fbm((p.xz+vec2f(p.y*F(.21),p.y*F(.14)))*F(.026))
    rock=smoothstep(F(.196),F(.517),F(1.)-n.y+F(.16)*v)
    coarse=fbm(p.xz*F(.0031))
    fields=mix(vec3f(F(.067),F(.133),F(.047)),vec3f(F(.36),F(.32),F(.137)),coarse*coarse)
    c=mix(fields,vec3f(F(.013),F(.066),F(.042)),smoothstep(F(.46),F(.66),v*F(.41)+coarse*F(.59)))
    c=mix(c,vec3f(F(.148),F(.136),F(.115))*(F(.53)+v*F(.97)),rock)
    c=mix(vec3f(F(.61),F(.467),F(.261))*(F(.79)+F(.26)*v),c,smoothstep(F(.55),F(5.8),p.y+F(2.)*coarse))
    rock_detail=fbm(vec2f(p.x*F(.031)+p.z*F(.026),p.y*F(.064)+sin(p.z*F(.004))*F(.66)))
    cliff=fbm(vec2f((p.z+p.x*F(.67))*F(.018),p.y*F(.009)+coarse))
    strata=fbm(vec2f((p.x-p.z)*F(.02),(p.y+p.x*F(.037)+p.z*F(.17))*F(.151)))
    c=c*(F(.4)+v*F(.45)+rock_detail*F(.27))
    c=c*(mix(F(1.),F(.49)+cliff*F(.52)+strata*F(.44),rock))
    grove=(F(1.)-smoothstep(F(.31),F(.58),F(1.)-n.y))*smoothstep(F(15.),F(100.),p.y)*(F(1.)-smoothstep(F(760.),F(1190.),p.y))
    c=mix(c,vec3f(F(.013),F(.067),F(.034))*(F(.48)+noise(p.xz*F(.25))*F(.91)),grove*smoothstep(F(.32),F(.65),coarse))
    gulley=fbm(vec2f((p.x*F(.75)-p.z)*F(.0065)+coarse*F(.82),(p.y+p.z*F(.26))*F(.019)))
    canopy=noise(p.xz*F(.134)+coarse)+F(.39)*noise(p.xz*F(.284))
    local=mix(F(1.),F(.32)+F(.99)*canopy,grove)
    c=c*(local*(F(.75)+F(.43)*gulley)*(F(.88)+F(.22)*cliff))
    outcrop=crags(p,footprint)*(F(.61)+F(.57)*gulley+F(.35)*v)
    c=mix(c,outcrop,F(.84)*rock*(F(1.)-smoothstep(F(890.),F(1270.),p.y-F(400.)*rock+(v-F(.5))*F(262.))))
    c=c*(F(1.)-F(.19)*smoothstep(F(.42),F(.76),rock_detail)*rock)
    if p.y>SNOW_START:
        pass
        snow=snowpack(p,n,v)
        c=mix(c,snow.rgb,snow.a)
        exposed=F(1.)-snow.a
    if rock*exposed>F(.001):
        pass
        n=normalize(mix(n,rock_face(p,n,footprint),rock*exposed))
    vis=vis*(F(1.)-F(.97)*s.paint.w)
    c=c*(F(1.)-F(.2)*s.paint.w)
    salt=noise(p.xz*F(.72))
    ridgelet=noise(p.xz*F(.121))
    wetline=p.y+F(.54)*salt+F(.71)*ridgelet
    if p.y>F(690.) and p.y<F(1292.):
        pass
        west=(p.x+F(6800.))*(p.x+F(6800.))+(p.z-F(4340.))*(p.z-F(4340.))<F(8317440.)
        east=(p.x-F(8920.))*(p.x-F(8920.))+(p.z+F(7930.))*(p.z+F(7930.))<F(7182400.)
        if west or east:
            pass
            h=p.y-select(F(1264.),F(738.),west)
            rim=smoothstep(-F(1.),F(.3),h)*(F(1.)-smoothstep(F(.75),F(6.8),h+ridgelet*F(2.)))*F(.88)
            gravel=mix(vec3f(F(.14),F(.127),F(.095)),vec3f(F(.32),F(.285),F(.216)),salt)
            c=mix(c,gravel*(F(.55)+F(.45)*smoothstep(F(.2),F(2.1),h)),rim)
    tide=(F(1.)-smoothstep(F(1.),F(2.48),wetline))*smoothstep(-F(2.5),F(.0),p.y)
    c=c*(F(1.)-tide*F(.47))
    if p.y<F(5.9) and dist<F(740.):
        pass
        beach=F(1.)-smoothstep(F(1.9),F(5.9),p.y)
        dunes=rotate(p.xz,F(.61))*vec2f(F(.57),F(2.29))
        dune=sin(dunes.y+F(4.07)*ridgelet+noise(dunes*F(.077))*F(6.42))
        flecks=noise(p.xz*F(7.25))
        close=F(1.)-smoothstep(F(.08),F(.41),footprint)
        grain=(F(.28)*(flecks-F(.5))-F(.33)*smoothstep(F(.83),F(.97),flecks))*close
        line=F(.16)*smoothstep(F(.66),F(.81),salt)
        c=c*(F(1.)+beach*(F(.064)*dune+grain+F(.14)*(ridgelet-F(.5))-line)*(F(1.)-smoothstep(F(430.),F(740.),dist)))
        c=c+(vec3f(F(.004),F(.012),F(.02))*beach*tide)
    flats=smoothstep(F(.68),F(.95),n.y)*smoothstep(F(2.),F(8.),p.y)*(F(1.)-smoothstep(F(670.),F(1010.),p.y))
    sward=rotate(p.xz,F(.417))
    rake=noise(sward*vec2f(F(.064),F(.48))+gulley)
    straw=noise(sward*F(.109)+ridgelet*F(.24))
    mulch=noise(sward*vec2f(F(.61),F(1.31)))
    fieldWear=smoothstep(F(.43),F(.8),F(.41)*coarse+F(.35)*straw+F(.24)*ridgelet)
    turf=mix(vec3f(F(.041),F(.088),F(.034)),vec3f(F(.252),F(.20),F(.091)),fieldWear)
    c=mix(c,turf,F(.42)*flats*(F(1.)-F(.72)*grove))
    c=c*(F(1.)+flats*(F(.34)*(straw-F(.5))+F(.23)*(rake-F(.5))*(F(1.)-smoothstep(F(.6),F(2.2),footprint)) +F(.24)*(mulch-F(.5))*(F(1.)-smoothstep(F(.18),F(.8),footprint))))
    yard=street_contact(p,dist)
    c=neighbourhood(c,p,footprint,n)
    lotMask=smoothstep(F(.87),F(.98),n.y)*smoothstep(F(1.3),F(3.5),p.y)
    c=mix(c,vec3f(F(.029),F(.086),F(.024))*(F(.66)+F(.72)*straw),yard.z*lotMask*F(.93))
    if yard.y>F(0.):
        pass
        slab=p.xz/F(3.6)
        joint=abs_(fract(slab)-F(.5))*F(3.6)
        cut=(F(1.)-smoothstep(F(.009),F(.024)+footprint*F(.45),min_(joint.x,joint.y)))*(F(1.)-smoothstep(F(.05),F(.47),footprint))
        cement=vec3f(F(.272),F(.264),F(.244))*(F(.73)+F(.18)*noise(floor(slab+F(.5)))+F(.32)*mulch-F(.29)*cut)
        c=mix(c,cement,yard.y*lotMask)
    c=city_floor(c,p,footprint)*yard.x
    c=resort_sand(c,p,n)
    c=runway(c,p.xz-g.pavement[0].xy,noise(p.xz*F(.84)),dist,footprint)
    if dist<F(380.):
        pass
        c=c*(F(.92)+noise(p.xz*F(3.31))*F(.16))
    if dist>F(2170.) and  not airport:
        pass
        return ("ret",mix(tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p)),hills(s),smoothstep(F(3290.),F(5180.),dist)))
    return ("fall",c,n,vis)
