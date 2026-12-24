#!/usr/bin/env python3
"""M04 Materials211 - aircraft materials (air.wgsl), full FP32 rewrite.

Input : root/graphics/shaders/air.wgsl, frozen Build 210 text. The block from
        "fn band(x:f32" up to "// Integrate a short angular exposure" must be
        byte-identical to the frozen one (sha256 below) and occur exactly once.
Output: the same file with only that block replaced (band, brdf,
        night_air_reflection, new helper lobe, air_fs, canopy_fs). Vertex pose
        (arcSocket, arcJetTurn, articulate, air_vs, shadow_vs) and rotor_fs stay
        byte-identical. No other file is read or written.
Use   : python3 -B patch.py ROOT     or     import patch; patch.apply(Path(ROOT))
"""
import hashlib
import pathlib
import sys

MARK = "// M04 Materials211: aircraft material rewrite"
START = "fn band(x:f32"
END = "// Integrate a short angular exposure"
OLD_BLOCK_SHA256 = "fac2d0a2da9e6d282360b6de6ecf31329eb1a118ec352dfb889f80e766f3bcd4"
# Generator anchors in native_shaders.rs that the new block must keep.
SKIN_START = "@fragment fn air_fs("
SKIN_END = "// Draw the outside canopy"
SKIN_DROP = ("if !at_night() && (abs(s.paint.w-10.)", "if g.seat.w>.5 && g.origin.w<.5 && (glass ||")

NEW_BLOCK = '''// M04 Materials211: aircraft material rewrite, full FP32. Pose, shadow
// vertices, entry points and every ray, shadow and texture sample site are
// unchanged. Integer powers are products and all sun lobes share one log2.
fn band(x:f32,w:f32,aa:f32)->f32{return 1.-smoothstep(w,w+aa,abs(fract(x+.5)-.5));}
fn brdf(n:vec3f,v:vec3f,l:vec3f,rough:f32,f0:vec3f)->vec3f{
 let h=normalize(v+l);let nh=sat(dot(n,h));let nv=max(.001,dot(n,v));let nl=max(.001,dot(n,l));
 let a2=sq(rough*rough);let k=sq(rough+1.)*.125;
 let d=a2/(PI*sq(nh*nh*(a2-1.)+1.));
 let e=1.-sat(dot(v,h));let e2=e*e;
 let f=f0+(1.-f0)*(e2*e2*e);
 return f*d/(4.*mix(nv,1.,k)*mix(nl,1.,k));
}
// Night clearcoat reflects the local scene rather than a city-wide wash.
// Use the same signed material tags and stable window cells as the facades.
fn night_air_reflection(p:vec3f,n:vec3f,r:vec3f,rough:f32)->vec3f {
 let sky=skyBase(r)*.036*smoothstep(-.15,.18,r.y);
 if g.optics.x<.5 || g.origin.w>.5 || p.y>1350. || (p.y>420. && r.y>=0.) {return sky;}
 let o=p+.08*n;
 let hit=city_ray(o,r,1100.);
 var light=vec3f(0.);
 if hit.d<1100. {
    let q=o+r*hit.d;
    light=street_lux(q,hit.face)*hit.color.rgb;
    if abs(hit.face.y)<.5 && hit.color.w>=0. {
       let ordinary=hit.color.w==49. || fract(hit.color.w)>.125;
       let fp=clamp(hit.d*(.002+.009*rough),.15,4.);
       light+=room_light(q,hit.face,fp,hit.color.w>=32.,false,ordinary);
    }
 }else if r.y<-.02 {
    var t=-o.y/r.y;
    if t>1450. {return sky;}
    t=(bed(o.xz+t*r.xz)-o.y)/r.y;
    if t<0. || t>1100. {return sky;}
    light=.49*street_lux(o+t*r,vec3f(0.,1.,0.));
 }else {return sky;}
 return min(light,vec3f(1.8))*(1.-.85*rough);
}
// Exponent k of a sun lobe from its shared log2. Same as pow(lobe,k).
fn lobe(lg:f32,k:f32)->f32{return exp2(k*lg);}
@fragment fn air_fs(s:Surface)->@location(0) vec4f{
 let p=s.local;let x=abs(p.x);let z=p.z;
 let v=normalize(g.eye.xyz-s.p);
 let normal=select(normalize(cross(dpdx(s.p),dpdy(s.p))),normalize(s.n),length(s.n)>.1);
 let n=select(-normal,normal,dot(normal,v)>0.);
 let night=at_night();
 // Twilight: no shadow-map sample, shadow ray or solar key, lobe or
 // highlight. Sky fill, reflections and lamps stay. Night is unchanged.
 let nosun=no_direct_sun();
 let l=g.sun.xyz;let nl=select(sat(dot(n,l)),0.,nosun && !night);
 var sunMask=1.;
 var vis=0.;
 if !nosun {
    sunMask=fuselage_sun(s.p,n,nl);
    vis=sunMask*(1.-.96*g.atmosphere.z)*sun_visibility(g.origin.xyz+s.p);
    if g.optics.x>.5 {vis*=town_sun(s.p+g.origin.xyz,0.);}
    else {vis*=district_shadow(s.p);}
 }
 let r=reflect(-v,n);let nv=sat(dot(n,v));
 let om=1.-nv;let om2=om*om;let om3=om2*om;
 let sunLog=log2(sat(dot(r,l)));
 if s.part>=20. {
    if s.paint.w>2.5 {return tonemap(s.paint.rgb*1.6);}
    let base=s.paint.rgb*s.paint.rgb;
    let hemi=.32+.20*n.y;
    let fresnel=om2*om2;
    if night {return tonemap(base*vec3f(.022,.034,.065)*hemi+vec3f(.01,.019,.032)*fresnel);}
    let metal=s.paint.w>.5;
    let lens=s.paint.w>1.5;
    let key=mix(vec3f(1.1,.61,.32),vec3f(1.19,1.11,1.),g.sun.w);
    let spec=lobe(sunLog,select(28.,95.,metal))*vis;
    var c=base*(late_fill()*vec3f(.76,.88,1.)*hemi+key*nl*vis)+key*spec*select(.11,.5,metal);
    c+=vec3f(.53,.72,.94)*sat(r.y+.2)*(fresnel*.14+select(.008,.071,lens));
    return tonemap(c);
 }
 let alloy=abs(s.paint.w-2.)<.35;
 let glass=s.part==2.;
 let panel=s.part==0.&&s.paint.w<2.5;
 let enamel=s.paint.w<1.5;
 let rubber=abs(s.paint.w-7.)<.35;
 let aft=s.part==9.||s.part==14.;
 let exhaust=s.part==9. && (s.paint.w==9. || s.paint.w==12.);
 let metal=select(select(.0,.33,enamel),.865,alloy);
 var c=pow(max(s.paint.rgb,vec3f(.001)),vec3f(1.78));
 let fin=p.y>.84&&x>1.6;
 let wing=p.y<.44&&x>2.15;
 let u=x-1.33;
 let chord=4.52-u*.17-z;
 let port=select(x+p.y*.36,p.y,fin);
 let uv=select(vec2f(port*1.56,z*.761-.17*port),vec2f((u+.17*z)*1.046,chord*1.03),wing);
 let aa=max(vec2f(.001),fwidth(uv));
 let detail=1.-smoothstep(.042,.178,max(aa.x,aa.y));
 let grain=noise(floor(uv)*.41);
 var chrome=0.;
 if panel {
   let bright=c.r>.25&&c.b>.2;
   if bright&&wing{
      let stripe=z-1.62-(x-4.)*.635;
      if abs(stripe)<.47{c=vec3f(.012,.041,.085);}
      if abs(stripe-.065)<.085||abs(stripe-.68)<.048||x>7.63{c=vec3f(.973,.236,.015);}
      if abs(stripe+.527)<.016||abs(x-7.449)<.027{chrome=.72;}
   }
   if fin{
      let stripe=p.y+.206*z;
      if stripe>2.48{c=vec3f(.012,.032,.069);}
      if abs(stripe-3.74)<.163||p.y>3.13{c=vec3f(1.,.28,.018);}
      if abs(stripe-3.48)<.044{c=vec3f(.92,.89,.84);}
      let hinge=abs(z-4.59-.317*p.y);
      c*=1.-.68*(1.-smoothstep(.006,.012+aa.y,hinge))*detail;
   }
   if bright&&!wing&&!fin{
      c*=vec3f(.845,.923,.972);
      let copper=1.-smoothstep(.026,.032+aa.y,abs(x-.812+.073*z));
      let enamel_arc=smoothstep(2.32,3.25,z)*(1.-smoothstep(5.3,6.09,z));
      c=mix(c,vec3f(.836,.231,.055),copper*enamel_arc);
   }
   c=mix(c,vec3f(.31,.36,.408),chrome);
   // Panel lines only shade painted panels. Same bands as before.
   let seam=max(band(uv.x,.0027,aa.x),band(uv.y,.0033,aa.y));
   let bevel=max(band(uv.x-.005,.0025,aa.x),band(uv.y-.006,.0035,aa.y));
   let rivets=band(uv.x-.024,.007,aa.x)*band(uv.y*10.,.064,aa.y*10.);
   c*=1.+.105*(grain-.5)+(.156*bevel-.474*seam-.504*rivets)*detail;
 }
 // Vary satin vs polished trim with the actual plate finish. The subtle
 // cool/warm change across adjacent metal panels avoids uniform grey chrome.
 let silver=alloy&&s.part==1.&&z<6.51;
 if silver{
   c*=mix(vec3f(.893,.957,1.08),vec3f(1.047,.98,.919),grain);
 }
 let polish=sat(metal+chrome);
 // Glass and rubber use fixed roughness; only other finishes need the
 // brushed variation sample.
 var rough=.143;
 if !glass {
   rough=.812;
   if !rubber {
      let satin=select(.362,.309-.081*sat(c.g),silver);
      let variation=noise(vec2f(uv.x*96.,uv.y*13.));
      rough=select(.31,satin,alloy)+.094*(grain-.5)+.092*(variation-.5)*detail;
   }
 }
 let skyReach=sat(n.y*.57+.5);
 var color=vec3f(0.);
 var fill=vec3f(0.);
 var key=vec3f(0.);
 if night {
    // Cool diffuse skylight on upward faces, narrow highlights on curved
    // metal. Compress bright reflected windows without lifting black paint.
    let coat=.024+.033*polish+.084*om3;
    let reflected=night_air_reflection(s.p+g.origin.xyz,n,r,min(.94,rough+.27));
    // A narrow cool bank of skylight picks out the shoulder of the
    // fuselage. Use world normals so roll moves the highlights across it.
    let horizonBand=exp(-abs(r.y-.14)*22.)*polish*skyReach;
    let skyKey=sat(dot(n,normalize(vec3f(-.68,.76,.14))));
    let reach2=skyReach*skyReach;
    let diffuse=.042+.33*reach2*reach2+.67*skyKey*skyKey*skyKey;
    let finish=mix(c,vec3f(dot(c,vec3f(.21,.72,.07))),.38);
    color=finish*vec3f(.021,.026,.034)*diffuse
        +coat*reflected/(1.+5.*reflected)+vec3f(.025,.028,.034)*horizonBand;
    if x>3.8 {
       let tip=vec3f(x-7.956,p.y+.105,z-1.94);
       let nav=select(vec3f(1.,.007,.002),vec3f(.002,1.,.19),p.x>0.);
       let strip=vec3f(max(0.,abs(x-5.805)-1.355),p.y-.08+.051*(x-4.5),z-1.70);
       color+=nav*.115*exp(-dot(tip,tip)*5.)+vec3f(.001,.012,.014)*exp(-dot(strip,strip)*12.);
    }
    if z>5.8 && x<2.4 {
       let hot=vec3f(x-.925,p.y,z-7.09);
       color+=vec3f(.055,.012,.002)*exp(-dot(hot,hot)*1.63)*g.power.z;
    }
    if abs(s.paint.w-10.)<.2 {color=s.paint.rgb*.21;}
    if abs(s.paint.w-11.)<.2 {color=s.paint.rgb*2.3;}
    if abs(s.paint.w-4.)<.2 {color=3.7*c;}
 }else {
    let sun=sunColor();
    let evening=(1.-smoothstep(.16,.58,l.y))*(1.-.74*sat(g.climate.x));
    // Keep broad skylight in shade but remove the solar lobe from
    // reflections behind an occluder. Low sun casts a crisp warm key.
    let occluded=(1.-sunMask)*smoothstep(.018,.161,nl);
    fill=late_fill()*(.087+.246*skyReach)*vec3f(.76,.88,1.)*(1.-.31*evening)*(1.-.29*occluded);
    key=sun*nl*vis*(1.04+1.12*evening);
    // Dry-flight exhaust tiles replace the whole skin color below.
    if !exhaust {
       var env=mix(vec3f(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r.y));
       let drift=marine_drift()*.00038;
       let distant=.39*noise(r.xz*4.12-drift)+.14*noise(r.xz*11.4-drift*2.76);
       env+=smoothstep(.21,.464,distant)*sat(r.y*12.)*.39;
       // Broad horizon reflection plus a narrow clearcoat highlight. The grain
       // fades as soon as a screen pixel can no longer resolve the brushing.
       env+=vec3f(.43,.482,.53)*exp(-abs(r.y-.044)*18.);
       let blocked=1.-vis;
       env=max(vec3f(.0),env-sun*blocked*(.454*lobe(sunLog,23.)+.81*lobe(sunLog,162.)+1.02*lobe(sunLog,920.)));
       env*=(1.-.38*occluded)*(1.-.27*evening);
       if glass {
          let tint=mix(vec3f(.009,.026,.045),vec3f(.126,.086,.044),pow(om,1.6));
          color=tint+env*(.13+.26*om2)+vec3f(.95,.56,.22)*vis*lobe(sunLog,356.);
       }else {
          let f0=mix(vec3f(.044),c,polish);
          let fs=f0+(1.-f0)*(om2*om3);
          color=c*(fill+key)*(1.-polish*.69);
          color+=env*fs*(.94-.36*rough);
          // Zero visibility or incidence adds nothing; skip the lobe there.
          if vis>0. && nl>0. {
             color+=min(brdf(n,v,l,rough,f0),vec3f(3.8))*sun*nl*vis*1.71;
          }
          if enamel||alloy{
            let coat=.048+.332*om3;
            color+=coat*(env*.78+sun*vis*lobe(sunLog,249.)*4.1);
          }
          if aft && enamel {
            let fold=abs(x-.925);
            let joint=z+.722*fold-.278*smoothstep(.398,.493,fold);
            let contact=smoothstep(5.85,6.34,joint);
            color*=1.-.42*contact;
            let jointMark=1.-smoothstep(.001,.008+aa.x,abs(joint-6.177));
            let hardware=1.-smoothstep(.005,.015+aa.x,length(vec2f(joint-6.137,fract(fold*8.45+.28)*.119-.06)));
            color*=1.-(.24*jointMark+.32*hardware)*detail*smoothstep(.17,.28,x);
            color*=1.-.27*max(band(z*.938,.0038,aa.y),band((x-.16*z)*1.13,.003,aa.x))*detail;
          }
          if aft && alloy {
            // Brushed, neutral metal. Dark expansion joints stay dark even at
            // grazing incidence. Brush coordinates are fixed to the rest pose.
            let grainMask=1.-smoothstep(.006,.037,aa.x+aa.y);
            let brush=1.+grainMask*(.37*(noise(vec2f(x*81.,z*8.))-.5)+.134*(noise(vec2f(x*33.,z*19.))-.5));
            let broad=.16+.37*skyReach+.23*sat(r.y)+.11*om2;
            let bandBase=sat(1.-abs(r.y-.15));let band2=bandBase*bandBase;let band4=band2*band2;
            let brushedLight=(.027+.21*band4*band4)*(.18+.82*skyReach);
            let seamShade=1.-.24*(1.-smoothstep(.017,.093,abs(x-.925)));
            let brushedWear=.83+.17*noise(vec2f(x*5.,z*11.));
            let soot=1.-.31*smoothstep(6.21,7.09,z);
            let skyLight=mix(vec3f(.79,.84,.94),vec3f(1.,.97,.89),skyReach);
            let satinMetal=c*brush*soot*brushedWear*(broad*skyLight+key*.38);
            color=satinMetal+(brushedLight*skyLight+min(vec3f(.42),color)*.16)*smoothstep(.03,.19,c.g);
            color*=seamShade;
            if s.part==9. {
               let border=abs(z+.46*abs(x-.925)-7.161);
               let wear=1.-smoothstep(.01,.13,border);
               let darken=mix(vec3f(.75,.69,.63),vec3f(1.),smoothstep(.08,.28,border));
               color=color*darken+.105*wear*sat(nl+.18)*smoothstep(.052,.14,c.g);
            }
            if p.y<0. {color*=.49;}
            if s.part==14. && x<.23 {
               let groove=1.-smoothstep(.004,.016+aa.x,abs(x-.059));
               color*=1.-.49*groove*detail;
            }
          }
       }
    }
 }
 if (!night && abs(s.paint.w-4.)<.2)||abs(s.paint.w-6.)<.2{color+=c*(2.+3.*pow(max(0.,sin(g.eye.w*6.28)),20.));}
 // The dark backplate and inset tiles receive no emission in dry flight.
 if exhaust {
    let heat=g.power.z;
    let local=vec2f(x-.925,p.y);
    let bar=abs(local.y+.019*sin(local.x*6.+g.eye.w*4.));
    let hot=(1.-smoothstep(.02,.26,bar))*(1.-.56*smoothstep(.32,.65,abs(local.x)));
    let noiseShimmer=noise(local*vec2f(17.,4.)+g.eye.w*vec2f(.7,8.));
    let inner=s.paint.w==9.;
    let ramp=mix(vec3f(1.,.05,.008),vec3f(1.,.42,.081),hot);
    let sideFade=1.-.9*smoothstep(.49,.706,abs(local.x));
    let gain=select(.01+.058*hot,.036+2.16*hot*hot,inner)*(.56+.65*noiseShimmer);
    let glint=1.-smoothstep(.13,.225,bar);
    let reflected=c*(fill+key*.07+.09)*select(.47+glint*.85,.28,inner);
    let ember=smoothstep(.10,.32,bar)*(.69+.31*noiseShimmer);
    let line=1.-smoothstep(.19,.46,abs(local.x));
    color=select(reflected,color*.14,night)+ramp*heat*gain*sideFade;
    if !inner {
       let depth=z+.17*abs(local.x)+.032*(noiseShimmer-.5);
       let recess=1.-smoothstep(.49,.73,abs(local.x));
       let rail=1.-smoothstep(.18,.23,bar);
       let hotEdge=1.-smoothstep(6.51,6.96,depth);
       let thinCore=exp(-sq((depth-6.65)*10.1))*recess;
       let coreColor=mix(vec3f(.74,.026,.005),vec3f(1.,.243,.014),thinCore);
       color+=heat*coreColor*ember*(hotEdge*.33+thinCore*select(1.63,.62,night))*(.76+line*.5);
       color+=heat*rail*hotEdge*vec3f(.51,.097,.008)*(.54+noiseShimmer)*sideFade;
    }
 }
 if max(g.aero.x,max(g.pulse.x,g.pulse.y))>.007 {
   let mist=mist_volume(-v,length(g.eye.xyz-s.p),s.clip.xy);
   color=mix(color,mist.color.rgb,mist.color.a);
 }
 if !at_night() && (abs(s.paint.w-10.)<.2 || abs(s.paint.w-11.)<.2) {discard;}
 // Do not let the exterior opaque hood/seat intersect the pilot's eyes.
 // Reflections still use the complete aircraft.
 if g.seat.w>.5 && g.origin.w<.5 && (glass || (x<1.12 && z> -5.73 && z< -1.43)) {discard;}
 return tonemap(color);
}

// Draw the outside canopy after the opaque seat and painted skin. Mirror and
// shadow passes keep their lightweight closed proxy to avoid reflection holes.
@fragment fn canopy_fs(s:Surface)->@location(0) vec4f{
 let v=normalize(g.eye.xyz-s.p);
 let n=normalize(s.n);
 let nv=dot(n,v);
 if nv<=0. {discard;}
 let om=1.-nv;let om2=om*om;
 let grazing=om2*om;
 let r=reflect(-v,n);
 if at_night(){
    // Full-strength scene reflection, independent of glass transmission.
    let reflected=night_air_reflection(s.p+g.origin.xyz,n,r,0.);
    let sky=skyBase(r)*smoothstep(-.09,.20,r.y);
    let moon=pow(sat(dot(r,MOON)),510.)*moon_strength();
    let sheen=vec3f(.042,.052,.069)*exp(-abs(r.y-.18)*32.)*sat(n.y);
    let coat=reflected+sky+sheen+vec3f(.54,.74,1.)*moon;
    let highlight=smoothstep(.027,.41,max(coat.r,max(coat.g,coat.b)));
    return vec4f(tonemap(coat).rgb,.37+.42*grazing+.18*highlight);
 }
 // Not night from here on: the former night factors are constant 1.
 let land=vec3f(.042,.086,.101);
 let sky=mix(land,skyBase(r),smoothstep(-.12,.09,r.y));
 let nosun=no_direct_sun();
 let light=select(sat(dot(r,g.sun.xyz)),0.,nosun);
 let coat=mix(vec3f(.011,.041,.065),vec3f(.21,.108,.045),grazing);
 // Keep the pilot visible at normal incidence. Approximate the second
 // interface by sampling the environment along the transmitted direction;
 // the actual interior still comes through via the existing alpha pass.
 let through=refract(-v,n,.667);
 let tint=vec3f(.49,.81,.913)*mix(horizon(),skyBase(through),smoothstep(.02,.6,through.y));
 let edge=om2*om2*om;
 let film=mix(vec3f(.79,.963,1.08),vec3f(1.09,.886,.715),smoothstep(.24,.86,om));
 // sunColor() is zero without direct sun, so the haze and cloud glint are too.
 var solar=vec3f(0.);
 if !nosun {
    let lg=log2(light);
    let haze=lobe(lg,37.)*.076+lobe(lg,470.)*1.83;
    let cloud=fbm(r.xz*2.8+r.y*4.-marine_drift()*.00038);
    solar=sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r.y*4.));
 }
 let polish=sky*(.14+.31*grazing+.24*edge)+solar;
 let sheen=.212+.426*grazing+.284*edge+.293*smoothstep(.82,.999,light);
 return vec4f(tonemap(coat+polish*film+tint*.052*(1.-edge)).rgb,sat(sheen));
}

'''


def _check_new_block(text):
    assert text.count(MARK) == 1
    assert text.count(SKIN_START) == 1 and text.count(SKIN_END) == 1
    skin = text[text.index(SKIN_START):]
    skin = skin[:skin.index(SKIN_END)]
    assert skin.count("discard;") == 2, "skin_fs anchor: expected two discard sites"
    kept = [ln for ln in skin.splitlines() if not ln.lstrip().startswith(SKIN_DROP)]
    assert len(kept) == len(skin.splitlines()) - 2, "skin_fs anchor lines changed"
    assert "discard" not in "\n".join(kept), "skin_fs would still contain discard"
    for word in ("g.sun.w", "g.climate.x", "g.atmosphere.x"):
        # Clear-dusk counts are asserted on the MSL; keep the WGSL reads in air_fs equal.
        old = {"g.sun.w": 1, "g.climate.x": 1, "g.atmosphere.x": 0}[word]
        assert skin.count(word) == old, f"uniform read count changed: {word}"


def apply(root):
    path = pathlib.Path(root) / "graphics" / "shaders" / "air.wgsl"
    text = path.read_text()
    if MARK in text:
        raise RuntimeError(f"M04 already applied to {path}")
    if text.count(START) != 1 or text.count(END) != 1:
        raise RuntimeError("air.wgsl anchors missing or repeated")
    a = text.index(START)
    b = text.index(END)
    if not a < b:
        raise RuntimeError("air.wgsl anchors out of order")
    digest = hashlib.sha256(text[a:b].encode()).hexdigest()
    if digest != OLD_BLOCK_SHA256:
        raise RuntimeError(f"air.wgsl material block differs from frozen input ({digest})")
    out = text[:a] + NEW_BLOCK + text[b:]
    _check_new_block(out)
    path.write_text(out)
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -B patch.py ROOT")
    print(f"M04 patched {apply(pathlib.Path(sys.argv[1]))}")
