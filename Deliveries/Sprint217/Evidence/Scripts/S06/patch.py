"""Sprint217 S06 · grass/shore exact-zero sample gates on M03stable (B).

apply(root) edits only root/graphics/shaders/scene.wgsl of an independent copy.
Scope: the shore/turf block of landscape() from `let ridgelet=` through the
sand_region blend (after S05's rock/snow block, before the runway grit).
Equations, operand order and the sampled coordinates are unchanged; a noise
sample is skipped only where every consumer of it has an exactly-zero weight,
and the stand-in value keeps each consumer finite and exactly unchanged
(mix(x,y,0)==x, a+b*0==a). No derivative, geometry, ray or sample-count change.
"""
import pathlib

MARK = "// S06 exact-zero gates"

OLD = """   let ridgelet=noise(p.xz*.121);
   let lakeside=p.y>690.&&p.y<1292.;
   var salt=0.;
   if p.y<5.9 || lakeside {salt=noise(p.xz*.72);}
   if lakeside {
     let west=(p.x+6800.)*(p.x+6800.)+(p.z-4340.)*(p.z-4340.)<8317440.;
     let east=(p.x-8920.)*(p.x-8920.)+(p.z+7930.)*(p.z+7930.)<7182400.;
     if west||east{
       let h=p.y-select(1264.,738.,west);
       let rim=smoothstep(-1.,.3,h)*(1.-smoothstep(.75,6.8,h+ridgelet*2.))*.88;
       let gravel=mix(vec3f(.14,.127,.095),vec3f(.32,.285,.216),salt);
       c=mix(c,gravel*(.55+.45*smoothstep(.2,2.1,h)),rim);
     }
   }
   if p.y<5.9 {
     let wetline=p.y+.54*salt+.71*ridgelet;
     let tide=(1.-smoothstep(1.,2.48,wetline))*smoothstep(-2.5,.0,p.y);
     c*=1.-tide*.47;
     if dist<740. {
       let beach=1.-smoothstep(1.9,5.9,p.y);
       let dunes=rotate(p.xz,.61)*vec2f(.57,2.29);
       let dune=sin(dunes.y+4.07*ridgelet+noise(dunes*.077)*6.42);
       let flecks=noise(p.xz*7.25);
       let close=1.-smoothstep(.08,.41,footprint);
       let grain=(.28*(flecks-.5)-.33*smoothstep(.83,.97,flecks))*close;
       let line=.16*smoothstep(.66,.81,salt);
       c*=1.+beach*(.064*dune+grain+.14*(ridgelet-.5)-line)*(1.-smoothstep(430.,740.,dist));
       c+=vec3f(.004,.012,.02)*beach*tide;
     }
   }
   // World-locked turf, aggregate and exposed soil on the survey.
   let flats=smoothstep(.68,.95,n.y)*smoothstep(2.,8.,p.y)*(1.-smoothstep(670.,1010.,p.y));
   let sward=rotate(p.xz,.417);
   let yard=street_contact(p,dist);
   let lotMask=smoothstep(.87,.98,n.y)*smoothstep(1.3,3.5,p.y);
   let lawn=yard.z*lotMask*.93;
   var straw=0.;
   if flats!=0. || lawn!=0. {straw=noise(sward*.109+ridgelet*.24);}
   var mulch=0.;
   if flats!=0. || yard.y>0. {mulch=noise(sward*vec2f(.61,1.31));}
   if flats!=0. {
     let rake=noise(sward*vec2f(.064,.48)+gulley);
     let fieldWear=smoothstep(.43,.8,.41*coarse+.35*straw+.24*ridgelet);
     let turf=mix(vec3f(.041,.088,.034),vec3f(.252,.20,.091),fieldWear);
     c=mix(c,turf,.42*flats*(1.-.72*grove));
     c*=1.+flats*(.34*(straw-.5)+.23*(rake-.5)*(1.-smoothstep(.6,2.2,footprint))
                   +.24*(mulch-.5)*(1.-smoothstep(.18,.8,footprint)));
   }
   c=neighbourhood(c,p,footprint,n);
   if lawn!=0. {c=mix(c,vec3f(.029,.086,.024)*(.66+.72*straw),lawn);}
   // Concrete forecourts with expansion joints anchored in world space.
   if yard.y>0. {
     let slab=p.xz/3.6;
     let joint=abs(fract(slab)-.5)*3.6;
     let cut=(1.-smoothstep(.009,.024+footprint*.45,min(joint.x,joint.y)))*(1.-smoothstep(.05,.47,footprint));
     let cement=vec3f(.272,.264,.244)*(.73+.18*noise(floor(slab+.5))+.32*mulch-.29*cut);
     c=mix(c,cement,yard.y*lotMask);
   }
   c=city_floor(c,p,footprint)*yard.x;
   if sand_region(p) {c=sand_blend(c,p,n,noise(p.xz*.043),ridgelet);}
"""

NEW = """   // S06 exact-zero gates (Sprint217). Same equations and order as M03.
   // Weights that depend only on p, n (already rock-updated) and yard are
   // hoisted so ridgelet, lake salt, flecks, rake, mulch and the forecourt
   // cement are sampled only where a consumer weight is non-zero. Stand-ins
   // (.5 / 0) are finite, so each skipped term stays exactly x*0 or mix(x,y,0).
   let flats=smoothstep(.68,.95,n.y)*smoothstep(2.,8.,p.y)*(1.-smoothstep(670.,1010.,p.y));
   let sward=rotate(p.xz,.417);
   let yard=street_contact(p,dist);
   let lotMask=smoothstep(.87,.98,n.y)*smoothstep(1.3,3.5,p.y);
   let lawn=yard.z*lotMask*.93;
   let lakeside=p.y>690.&&p.y<1292.;
   var s06_west=false;var s06_east=false;
   if lakeside {
     s06_west=(p.x+6800.)*(p.x+6800.)+(p.z-4340.)*(p.z-4340.)<8317440.;
     s06_east=(p.x-8920.)*(p.x-8920.)+(p.z+7930.)*(p.z+7930.)<7182400.;
   }
   // ridgelet feeds the lake rim, the shore (y<5.9), straw (flats|lawn),
   // fieldWear (flats) and the resort shelf (sand_region, up to 6.8 m).
   var ridgelet=0.;
   if p.y<5.9 || s06_west || s06_east || flats!=0. || lawn!=0. || sand_region(p) {ridgelet=noise(p.xz*.121);}
   var salt=0.;
   if p.y<5.9 {salt=noise(p.xz*.72);}
   if s06_west||s06_east{
     let h=p.y-select(1264.,738.,s06_west);
     let rim=smoothstep(-1.,.3,h)*(1.-smoothstep(.75,6.8,h+ridgelet*2.))*.88;
     if rim!=0. {
       salt=noise(p.xz*.72);
       let gravel=mix(vec3f(.14,.127,.095),vec3f(.32,.285,.216),salt);
       c=mix(c,gravel*(.55+.45*smoothstep(.2,2.1,h)),rim);
     }
   }
   if p.y<5.9 {
     let wetline=p.y+.54*salt+.71*ridgelet;
     let tide=(1.-smoothstep(1.,2.48,wetline))*smoothstep(-2.5,.0,p.y);
     c*=1.-tide*.47;
     if dist<740. {
       let beach=1.-smoothstep(1.9,5.9,p.y);
       let dunes=rotate(p.xz,.61)*vec2f(.57,2.29);
       let dune=sin(dunes.y+4.07*ridgelet+noise(dunes*.077)*6.42);
       let close=1.-smoothstep(.08,.41,footprint);
       var flecks=.5;
       if close!=0. {flecks=noise(p.xz*7.25);}
       let grain=(.28*(flecks-.5)-.33*smoothstep(.83,.97,flecks))*close;
       let line=.16*smoothstep(.66,.81,salt);
       c*=1.+beach*(.064*dune+grain+.14*(ridgelet-.5)-line)*(1.-smoothstep(430.,740.,dist));
       c+=vec3f(.004,.012,.02)*beach*tide;
     }
   }
   // World-locked turf, aggregate and exposed soil on the survey.
   let s06_rake=1.-smoothstep(.6,2.2,footprint);
   let s06_mulch=1.-smoothstep(.18,.8,footprint);
   let s06_cement=yard.y>0. && yard.y*lotMask!=0.;
   var straw=0.;
   if flats!=0. || lawn!=0. {straw=noise(sward*.109+ridgelet*.24);}
   var mulch=.5;
   if (flats!=0. && s06_mulch!=0.) || s06_cement {mulch=noise(sward*vec2f(.61,1.31));}
   if flats!=0. {
     var rake=.5;
     if s06_rake!=0. {rake=noise(sward*vec2f(.064,.48)+gulley);}
     let fieldWear=smoothstep(.43,.8,.41*coarse+.35*straw+.24*ridgelet);
     let turf=mix(vec3f(.041,.088,.034),vec3f(.252,.20,.091),fieldWear);
     c=mix(c,turf,.42*flats*(1.-.72*grove));
     c*=1.+flats*(.34*(straw-.5)+.23*(rake-.5)*(1.-smoothstep(.6,2.2,footprint))
                   +.24*(mulch-.5)*(1.-smoothstep(.18,.8,footprint)));
   }
   c=neighbourhood(c,p,footprint,n);
   if lawn!=0. {c=mix(c,vec3f(.029,.086,.024)*(.66+.72*straw),lawn);}
   // Concrete forecourts with expansion joints anchored in world space.
   if s06_cement {
     let slab=p.xz/3.6;
     let joint=abs(fract(slab)-.5)*3.6;
     let cut=(1.-smoothstep(.009,.024+footprint*.45,min(joint.x,joint.y)))*(1.-smoothstep(.05,.47,footprint));
     let cement=vec3f(.272,.264,.244)*(.73+.18*noise(floor(slab+.5))+.32*mulch-.29*cut);
     c=mix(c,cement,yard.y*lotMask);
   }
   c=city_floor(c,p,footprint)*yard.x;
   if sand_region(p) {c=sand_blend(c,p,n,noise(p.xz*.043),ridgelet);}
"""

CLEAR = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def apply_text(src: str) -> str:
    if MARK in src:
        raise RuntimeError("S06 already applied")
    if src.count(OLD) != 1:
        raise RuntimeError(f"S06 anchor count {src.count(OLD)} != 1")
    out = src.replace(OLD, NEW)
    for k in CLEAR:
        if out.count(k) != src.count(k):
            raise RuntimeError(f"clear read count changed: {k}")
    return out


def apply(root: pathlib.Path) -> None:
    root = pathlib.Path(root)
    f = root / "graphics" / "shaders" / "scene.wgsl"
    f.write_text(apply_text(f.read_text()))
