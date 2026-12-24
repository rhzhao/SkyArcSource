#!/usr/bin/env python3
"""M02 water materials (Materials 211, node 0.10.25). FP32, equivalent rewrite.

apply(root): root is the temporary copy's repository root. Updates in place
  root/graphics/shaders/waves.wgsl   (whole file; carriers with constant omega)
  root/graphics/shaders/scene.wgsl   (lake/river branch of landscape, sea section)
Touches nothing else. Refuses a second application and any drifted input.
Run standalone:  python3 -B patch.py ROOT
"""
import hashlib, pathlib, sys

WAVES_SHA = "6917dc6e3eba6fda854fb895df423c64e7a9a591ce594d968d98822835f54b63"
LAKE_START = "    let a=packet(p.xz,g.eye.w,"
LAKE_END = "    if sunset() && s.paint.w>.5 {surface*=vec3f(1.03,.67,.84);}\n    return tonemap(fog(surface,s.p));\n"
LAKE_SHA = "c221d57a15590d440843cbebdb96d319e6761153586730daf61d4a9756585b75"
SEA_START = "// One envelope for the displaced sea"
SEA_SHA = "e219b7177c857b5a8cdc372e6903b657b672c150f7c8e1981510c28874f1e3fc"
MARKERS = ("fn carrier(", "// M02 lakes and rivers.", "// M02 sea.")

NEW_WAVES = r'''// Shared with the offline GPU probe. Eight 0.7.4 carriers and the coordinate Jacobian.
// M02: each carrier's deep-water frequency sqrt(9.81*|k|) depends only on its
// fixed wave vector, so callers pass it as a constant instead of evaluating two
// vector square roots per call. Values are the FP32 results of the same formula.
fn carrier(p:vec2f,t:f32,amplitude:vec4f,kx:vec4f,kz:vec4f,omega:vec4f,phase:vec4f)->vec3f{
 let theta=kx*p.x+kz*p.y-omega*t+phase;
 let s=sin(theta);let d=amplitude*cos(theta)*(1.+.44*s);
 return vec3f(dot(amplitude,s+.22*(s*s-.5)),dot(d,kx),dot(d,kz));
}
fn swell(xz:vec2f,t:f32)->vec3f{
 let u=dot(xz,vec2f(.009,-.018))+.114*t;
 let v=dot(xz,vec2f(.029,.013))-.193*t;
 let su=sin(u);let cu=cos(u);let sv=sin(v);let cv=cos(v);
 let p=xz+vec2f(7.2*su+2.3*cv,4.8*sv-5.3*cu);
 let h=carrier(p,t,vec4f(.382,.222,.153,.091),vec4f(.070,.098,.137,.178),vec4f(.032,.027,-.024,.115),vec4f(.868937016,.998598993,1.16809106,1.44184256),vec4f(0.,1.36,3.41,5.235))+
       carrier(p,t,vec4f(.041,.037,.026,.018),vec4f(-.066,.240,.169,.045),vec4f(.132,.042,-.133,.203),vec4f(1.20323086,1.54602063,1.45248771,1.42820609),vec4f(4.68,1.1,2.65,3.92));
 let a=7.2*h.y*cu+5.3*h.z*su;
 let b=4.8*h.z*cv-2.3*h.y*sv;
 return vec3f(h.x,h.y+.009*a+.029*b,h.z-.018*a+.013*b)*(2.49/1.11);
}
'''
NEW_LAKE = r'''    // M02 lakes and rivers. Same inputs, terms and order as Build 210; noise
    // reads are skipped only where their weight is exactly zero.
    let strong=period_has(PERIOD_STRONG_WAVES);
    let lit_water=period_has(PERIOD_LIT_WATER);
    let falls=s.paint.w>.5;
    let a=carrier(p.xz,g.eye.w,vec4f(.106,.069,.043,.026),vec4f(.198,.276,.236,.406),vec4f(-.144,-.118,-.279,.082),vec4f(1.54975736,1.71599376,1.89336753,2.01575851),vec4f(3.24,1.36,4.91,.77));
    let flow=sat(s.paint.x);
    let rapid=flow*smoothstep(.06,.42,s.paint.y);
    // Integrate noise over two alternating bounded phases. A single
    // displacement proportional to absolute time stretches at river bends.
    let current=vec2f(cos(s.paint.z),sin(s.paint.z))*(2.4+5.8*rapid)*flow;
    let phase=fract(g.eye.w*.24);
    let advect=current*(phase-.5)*4.16667;
    let next=current*(fract(phase+.5)-.5)*4.16667;
    let weight=abs(phase*2.-1.);
    // The advected stream feeds the current ripples and braid (flow>0), the
    // strong-wave jitter and the falls. Still water without them never reads it.
    var stream=0.;
    if flow>0. || strong || falls {
       stream=mix(noise((p.xz-advect)*.115),noise((p.xz-next)*.115),weight);
    }
    // Wavelets fade out completely at 675 m.
    var ripples=vec2f(0.);
    if dist<675. {
       let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+
                 gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;
       ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));
    }
    let wind=select(1.,mix(1.62,1.,flow),strong);
    let jitter=select(1.,(.52+.64*stream)*(1.-.80*smoothstep(300.,1800.,dist)),strong);
    let slopes=vec3f(-a.y,0.,-a.z)*mix(.42,.85,flow)*jitter+vec3f(ripples.x,0.,ripples.y);
    let incoming=normalize(s.p-g.eye.xyz);
    // The high lake uses downward-facing vertices. Always orient the normal
    // before perturbing it, and prefilter subpixel wavelets in plan view.
    let water_n=normalize(select(-s.n,s.n,s.n.y>=0.)+slopes*wind*(1.-.64*smoothstep(.7,5.,footprint)));
    let mirror_ray=reflect(incoming,water_n);
    let depth=max(0.,p.y-bed(p.xz));
    let nv=sat(dot(-incoming,water_n));
    // Approximate the refracted return path and the downwelling light path.
    // Coefficients are artistic, in inverse metres. Sediment shortens the
    // clear path in rivers. Only the bottom term inherits the bed colour.
    let optical=depth*(1.+inverseSqrt(.44+.56*nv*nv));
    let sediment=smoothstep(.02,.45,flow);
    let transmission=exp(-optical*mix(vec3f(.33,.155,.147),vec3f(.64,.39,.44),sediment));
    let bottom=mix(vec3f(.172,.157,.118),vec3f(.113,.112,.085),sediment);
    let scatter=mix(vec3f(.009,.033,.046),vec3f(.015,.039,.038),sediment);
    var fill=vec3f(.70,.34,.62);
    if !lit_water {fill=mix(vec3f(1.),vec3f(.61,.48,.63),twilight());}
    let floor=mix(scatter,bottom,transmission)*fill;
    let braid=mix(noise(p.xz*.087+.08*vec2f(a.y,a.z)),stream,flow);
    var foam=(1.-smoothstep(.16,.91,depth))*smoothstep(.46,.81,braid)*(.34+.23*sin(a.x*4.+g.eye.w));
    // Riffles scale with rapid, which is 0 on still water.
    if rapid>0. {
       let riffles=rapid*mix(noise((p.xz-advect)*vec2f(.31,.135)),noise((p.xz-next)*vec2f(.31,.135)),weight)*smoothstep(.38,.74,braid);
       let whitewater=smoothstep(.55,.81,stream)*(.48+.52*noise(p.xz*.54+vec2f(a.x)));
       foam=max(foam,riffles*whitewater*(.2+.56*(1.-smoothstep(1.,7.,depth))));
    }
    let grazing=1.-nv;
    let fresnel=(.046+.83*pow(grazing,4.))*(1.-.58*rapid);
    let froth_color=select(vec3f(.62,.75,.76),vec3f(.50,.36,.51),lit_water);
    if period_has(PERIOD_COAST_SPRAY) && flow<.95 && depth<4.2 && dist<1960. {
       foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
    }
    // Reflected sky and scene keep full strength without a solar umbra.
    let exposure=select(select(mix(.65,1.,sat(light*vis)),water_light(light*vis),lit_water),1.,nosun);
    let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);
    let shore=water_radiance(p,mirror_ray,dist)*exposure;
    let foot=abs(p.xz-vec2f(-7936.,4912.));
    let pier=min(max(foot.x-18.,foot.y-4.),max(foot.x-2.5,abs(p.z-4948.)-32.));
    let pitch=clamp(round((p.x+7936.)/4.8+2.5),0.,5.);
    let mooring=p.xz-vec2f(-7936.+4.8*(pitch-2.5),4905.2);
    let hull=length(mooring*vec2f(1.04,.41));
    let hull_ao=.44+.56*smoothstep(.32,1.39,hull+.42*a.x);
    let contact=(.64+.36*smoothstep(-1.,2.56,pier+.53*a.x))*hull_ao;
    let lake=mix(floor*(.95+.10*braid)*shade_lake,shore,fresnel)*contact;
    let rim=pow(sat(dot(mirror_ray,g.sun.xyz)),465.)*.93*select(1.,smoothstep(.04,.45,vis),lit_water);
    var surface=mix(lake+rim*sunColor()*light*vis,froth_color*shade_lake,foam);
    if falls {
       // Vertical advection on falling water, outgoing breakers on the pool.
       let plunge=smoothstep(.52,2.5,s.paint.y)*smoothstep(.14,.7,flow);
       // Avoid multiplying interpolated directions by kilometre-scale positions.
       let east=p.x>7300.;
       let upper=p.z< -5700.;
       let pivot=select(select(select(vec2f(5637.,-4207.),vec2f(5071.,-7345.),upper),vec2f(9048.,-4722.),east),vec2f(3276.,-4989.),p.x<3500.);
       let lateral=select(select(select(vec2f(.985,.173),vec2f(.982,.189),upper),vec2f(.841,.541),east),vec2f(.90,.436),p.x<3500.);
       let crossflow=dot(p.xz-pivot,lateral)+1.6*noise3(p*.04+vec3f(0.,g.eye.w*.45,0.));
       let burst=sat(s.paint.w-1.);
       let seam=noise(vec2f(crossflow*.081,p.y*.009+g.eye.w*.23));
       let rope=noise(vec2f(crossflow*.32+seam,(p.y+31.*g.eye.w)*.042));
       let lace=noise(vec2f(crossflow*.77+.33*seam,(p.y+47.*g.eye.w)*.078));
       let strands=smoothstep(.22,.79,.42*seam+.38*rope+.20*lace);
       let aerated=mix(vec3f(.037,.144,.165),vec3f(.53,.67,.725),.07+.89*strands);
       let wash=smoothstep(.034,.29,s.paint.y)*flow;
       let breaking=smoothstep(.44,.82,stream+.18*(braid-.5)+.22*(lace-.5));
       surface=mix(surface,vec3f(.52,.68,.73)*shade_lake,wash*breaking*.57);
       let froth=smoothstep(.17,.81,burst*1.28+.49*(stream-.45))*smoothstep(.01,.16,burst);
       let spray=smoothstep(.22,.76,noise(p.xz*.16+g.eye.w*.83)+.44*(stream-.5));
       surface=mix(surface,vec3f(.57,.73,.77)*shade_lake,froth*(.51+.49*spray));
       surface=mix(surface,aerated*mix(.38,1.,light*vis),plunge);
       if sunset() {surface*=vec3f(1.03,.67,.84);}
    }
    return tonemap(fog(surface,s.p));
'''
NEW_SEA = r'''// One envelope for the displaced sea and every shading term derived
// from it. Horizontal range fade, then the damping over shallow beds.
// M02 sea. Same inputs, terms and order as Build 210. Visibility of the sea
// itself is owned by SEA. Texture reads are skipped only where their weight
// is exactly zero; the result of every skipped term is the value it replaced.
fn swell_fade(dist:f32)->f32{return 1.-smoothstep(690.,1008.,dist);}
fn swell_depth(depth:f32)->f32{
 return mix(select(.15,.26,period_has(PERIOD_STRONG_WAVES)),1.,smoothstep(-.8,7.,depth));
}
fn ocean(p:vec2f,dist:f32)->vec3f{
 if dist>=1008.{return vec3f(0.);}
 return surface_swell(p)*swell_fade(dist);
}
fn grid_axis(v:f32)->f32{return v*(65.+v*v*(850.+v*v*v*v*35000.));}
@vertex fn sea_vs(@builtin(vertex_index) i:u32)->Surface{
 let uv=vec2f(f32(i%385u),f32(i/385u))/192.-1.;
 let xz=vec2f(grid_axis(uv.x),grid_axis(uv.y))+g.eye.xz;
 let xy=xz+g.origin.xz;
 let d=length(xz-g.eye.xz);
 let water=ocean(xy,d);
 let depth=-bed(xy);
 let p=vec3f(xz.x,water.x*swell_depth(depth)-g.origin.y,xz.y);
 let norm=vec3f(-water.y,1.,-water.z);
 let level=vec3f(xy.x,0.,xy.y);
 // Twilight and night: no solar occlusion query (Apple maps it to ridge_eclipse).
 var eclipse=0.;
 if !no_direct_sun() {eclipse=water_shadow(level);}
 return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.,vec2f(eclipse,sun_visibility(level)));
}
fn gradient(u:vec2f)->vec2f{
 let v=u*256.;
 let x=noise(v+vec2f(.43,.0))-noise(v-vec2f(.43,.0));
 let y=noise(v+vec2f(.0,.43))-noise(v-vec2f(.0,.43));
 return vec2f(x,y);
}
@fragment fn sea_fs(s:Surface)->@location(0) vec4f{
 let xz=s.local.xy;let v=normalize(g.eye.xyz-s.p);
 let ray=g.eye.xyz-s.p;let dist=length(ray);
 let strong=period_has(PERIOD_STRONG_WAVES);
 // Build157: seen from above, the metre-high 35-90 m swell reads as broad
 // deep-blue and bright-cyan bands (crest scatter plus coherent sky tilt).
 // Keep its averaged tone there. Skimming views (low v.y) are unchanged,
 // and the short ripples, catspaws and shore foam are not attenuated.
 let aerial=smoothstep(.14,.42,v.y)*smoothstep(150.,430.,dist);
 // Far islands and ridges cover only a few rows in the mirror. Keep their
 // silhouettes coherent; the near water keeps the full distortion.
 let steady=1.-.55*smoothstep(1200.,5200.,dist);
 let drift=vec2f(-.737,.166)*g.eye.w;
 let broad=fbm(xz*.023);
 let w=(xz+drift+vec2f(.31,.51)*broad);
 let u=rotate(xz,.78)-drift*.85;
 // ---- Wave surface. Each band is read only inside its own fade range.
 var slope=vec2f(0.);
 if dist<760.{
    slope=(gradient(w/410.)*.19+gradient(u/173.)*.14)*(1.-smoothstep(145.,760.,dist));
    if dist<154.{slope+=(gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054)*(1.-smoothstep(16.,154.,dist));}
 }
 var distant=vec3f(0.);
 if dist>90.{distant=ocean(xz,dist);}
 var tilt=vec2f(0.);
 if dist>150.{tilt=gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;}
 let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+tilt;
 var catspaw=vec2f(0.);
 if dist>160.&&dist<8400.{
    let wind=rotate(xz,.63)*vec2f(1.,3.1)+drift;
    catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;
 }
 let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));
 let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));
 let fetch=noise(rotate(xz,.42)*vec2f(.004,.022)+drift*.003);
 let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,strong);
 let n=normalize(vec3f(chop.x,1.,chop.y));
 let nv=sat(dot(n,v));let r=reflect(-v,n);
 if at_night(){
    let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));
    let shimmer=glint*pow(fetch,4.)*(.3+broad);
    let sea=moon_water(r,nv)+vec3f(.004,.006,.009)*shimmer;
    let surface=tonemap(fog(sea,s.p)).rgb;
    // The pass and its consumers share a single validity weight. Never
    // sample the previous daylight reflection after climbing above range.
    if g.atmosphere.w<=0. {return vec4f(surface,1.);}
    let mirror=textureSampleLevel(reflected,repeat_samp,uv,0.).rgb;
    // Attenuate broad reflected cloud light more than small, bright windows.
    let highlights=smoothstep(.026,.31,max(mirror.r,max(mirror.g,mirror.b)));
    let f=g.atmosphere.w*(.088+.22*pow(1.-nv,3.)+.29*highlights)*water_reflection_visibility(s.p);
    return vec4f(surface+mirror*vec3f(.66,.75,.82)*f,1.);
 }
 // ---- Body: absorption, bed, scattering. Day, dusk and twilight only.
 let sky=sky_from(g.origin.xyz+s.p,vec3f(r.x,max(.018,r.y),r.z));
 let light=g.sun.xyz;
 let lit_water=period_has(PERIOD_LIT_WATER);
 let coast=period_has(PERIOD_COAST_SPRAY);
 // Relative swell amplitude at this pixel, exactly as sea_vs displaced it
 // (range fade, shallow damping, strong-wave gain). 0 on the flat far sea
 // and on the beach, so the averaged tone never exceeds the real one.
 let swellAmp=swell_fade(length(s.p.xz-g.eye.xz))*swell_depth(s.paint.x)*select(1.,1.38,strong);
 let swellSq=swellAmp*swellAmp;
 var depth=s.paint.x;
 if coast && depth<26. && dist<1960. {
    depth=mix(-bed(xz),depth,smoothstep(950.,1960.,dist));
 }
 let shallows=1.-smoothstep(2.,17.,depth);
 var kelp=0.;var sand=0.;
 if depth<17. {
    kelp=noise(xz*.088+vec2f(.5*broad));
    sand=noise(rotate(xz,.48)*vec2f(.45,1.6)+vec2f(.1*drift.y));
 }
 var bottom=mix(vec3f(.014,.114,.105),vec3f(.105,.368,.34),smoothstep(.09,.86,kelp+.24*sand));
 if g.optics.x>.5 && depth<6. && dist<360. && depth>.05 {
    let floor=vec3f(xz.x,-depth,xz.y);
    var reef=0.;
    if !no_direct_sun() {reef=detail_sun(floor,dist);}
    bottom*=mix(.32,1.,reef);
    if all(abs(xz-vec2f(3690.,21584.))<vec2f(44.,65.)) {
       let rayIn=refract(-v,n,.751);
       let branch=flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false);
       let waterTint=exp(-vec3f(.48,.18,.13)*branch.d);
       bottom=mix(bottom,branch.rgb*waterTint,branch.weight*(1.-smoothstep(165.,360.,dist)));
    }
 }
 let shelf=smoothstep(.29,.83,noise(xz*.003)+.17*(broad-.5));
 let basin=mix(vec3f(.004,.035,.048),vec3f(.011,.062,.066),shelf);
 let absorb=mix(basin,bottom*vec3f(.87,.77,.63),shallows);
 let fres=.022+.955*pow(1.-nv,4.35);
 // Mean of smoothstep(-.22,.92,h) over the swell field at that amplitude
 // (offline fit of waves.wgsl, max error .001): .097 flat, .336 full swell.
 let crest=mix(smoothstep(-.22,.92,s.local.z),.097+.336*swellSq/(swellSq+.4),aerial);
 // ---- Direct light. Twilight: no forward sun scatter, shadow rays or solar
 // umbra pattern. Body and foam take the uniform umbra; reflections keep
 // full exposure. The setting sun also shades the reflected environment and foam.
 let nosun=no_direct_sun();
 let scattering=vec3f(.005,.087,.066)*crest*(.38+select(sat(dot(v,-light)),0.,nosun));
 var vis=0.;
 if !nosun {
    vis=flight_sun(s.p)*(1.-.97*s.occlusion.x);
    if g.optics.x>.5 {vis*=town_sun(g.origin.xyz+s.p,dist);}
    else {vis*=district_shadow(s.p);}
    let water_world=g.origin.xyz+s.p;
    if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}
 }
 let direct=vis*s.occlusion.y;
 let exposure=select(select(1.,water_light(direct),lit_water),1.,nosun);
 let swellTone=mix(broad,.5,.55*aerial);
 var body=(absorb*(.54+.48*swellTone)+scattering*.74)*mix(vec3f(.135,.176,.24),vec3f(1.),direct);
 var whitecap=vec3f(.784,.895,.859)*mix(.23,1.,direct);
 var specular=fres;
 var mirrorTint=vec3f(.71,.84,.91);
 if lit_water{
    // Distinguish light leaving the water from reflected sky. Reuse the
    // same body on scene-ray hits, even when no planar mirror is present.
    let deep=mix(vec3f(.016,.011,.031),vec3f(.037,.021,.045),shelf);
    let sandGlow=mix(vec3f(.041,.023,.049),vec3f(.113,.064,.078),kelp*.72+sand*.28);
    // Mean of smoothstep(.26,1.95,h): 0 on flat water, .10 at full swell.
    let through=vec3f(.047,.016,.025)*mix(smoothstep(.26,1.95,s.local.z),.093*swellSq,aerial);
    body=(mix(deep,sandGlow,shallows)*(.76+.43*swellTone)+through)*mix(.34,1.,direct);
    whitecap=mix(vec3f(.050,.034,.076),vec3f(.63,.43,.50),direct);
    specular=.104+.855*pow(1.-nv,3.6);
    mirrorTint=vec3f(.92,.83,.89);
 }
 var c=mix(body,sky*(.36+.177*swellTone)*exposure,specular);
 // ---- Planar mirror. In RT mode the planar pass has no player aircraft.
 // Keep its sky, small boats and distant scenery only as fallback for
 // missed rays. No solar lobe in twilight, so the mirror is not dimmed
 // towards the sun.
 let shine=select(sat(dot(r,light)),0.,nosun);
 // Fraction of the sun path hidden behind a mirrored island, ridge, hull or
 // building. The mirror pass writes alpha 1 for geometry and 0 for its sky
 // (clouds and haze included), so open sea in any weather keeps the glint.
 var reflection=vec3f(0.);
 var blocked=0.;
 if g.atmosphere.w>0. {
    let uv=s.clip.xy/g.size.xy;
    let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));
    let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));
    var mixed=textureSampleLevel(reflected,repeat_samp,lookup,0.);
    // The vertical smudge is weighted by glint, 0 inside 160 m and beyond 8.4 km.
    if glint>0. {
       let smudge=vec2f(.0005,.0018+.0017*broad);
       let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+
            textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));
       mixed=mix(mixed,blur,.61*glint);
    }
    reflection=mixed.rgb;
    blocked=g.atmosphere.w*sat(mixed.a);
 }
 let sunpath=glint*(.12+.88*fetch)*(.38+.62*broad);
 c+=sunColor()*direct*(1.-blocked)*select(1.,smoothstep(.04,.46,vis),lit_water)*(pow(shine,41.)*.22*sunpath+pow(shine,210.)*.63+pow(shine,950.)*4.78+pow(shine,5500.)*14.);
 // ---- Foam. Irregular breakers slide up the beach and leave separate
 // islands of fading foam in the trough. World-space coordinates keep the
 // wash fixed. Coast spray replaces the ordinary breakers entirely. Outside
 // each branch's depth and range windows every foam term is exactly zero.
 var foam=0.;
 if coast {
    if dist<620. || (depth<7.6 && dist<1960.) {
       let foamNoise=fbm(w*.52);
       foam=smoothstep(1.28,2.25,s.local.z+.17*broad)*smoothstep(.38,.79,foamNoise)*.55*(1.-smoothstep(150.,620.,dist));
       if depth<7.6 && dist<1960. {foam=max(foam,shore_wash(xz,depth,dist,0.,foamNoise));}
    }
 }else if depth<17. || dist<206. {
    let foamNoise=fbm(w*.52);
    let phase=depth*.57+g.eye.w*.315+kelp*.44+.74*broad;
    let front=fract(phase);
    var lace=0.;
    if depth<4.33 {lace=noise((xz+drift*.46)*.62);}
    let foamline=1.-smoothstep(.045,.165,abs(front-.58+.134*(lace-.5)));
    let sheet=smoothstep(.12,.49,front)*(1.-smoothstep(.52,.76,front));
    let surf=(1.-smoothstep(.88,4.33,depth))*(.065+foamline*.89+sheet*.54*lace);
    let swash=shallows*smoothstep(.54,.92,sand)*smoothstep(.21,.62,foamNoise)*.22;
    let breaking=smoothstep(.88,1.55,s.local.z+.136*broad)*smoothstep(.54,.85,foamNoise)*.62;
    foam=sat(swash+(surf+breaking*(1.-smoothstep(56.,206.,dist)))*smoothstep(.26,.66,foamNoise)*1.23);
 }
 c=mix(c,whitecap,foam);
 // ---- Traced reflection.
 var coverage=0.;
 if g.optics.x>.5 && dist<3900. {
    // Short waves broaden the lobe. Keep the long-wave surface slope
    // coherent across neighbouring pixels to prevent sparkling silhouettes.
    let slopeRT=mix(delta*.44+chop*.16,chop,smoothstep(62.,240.,dist));
    let normalRT=normalize(vec3f(slopeRT.x,1.,slopeRT.y));
    let rayRT=reflect(-v,normalRT);
    let hit=scene_ray(g.origin.xyz+s.p+vec3f(0.,.035,0.),rayRT,dist*.001,dist,true);
    coverage=hit.weight*(1.-smoothstep(2350.,3900.,dist));
    // Replace the sky contribution in linear radiance. Preserve the water
    // body, suppress the sun glint behind a hit and leave foam on top.
    var spec=specular;
    var tint=mirrorTint;
    if !lit_water {
       spec=.042+.91*pow(1.-sat(dot(v,normalRT)),3.8);
       tint=vec3f(.77,.88,.94);
    }
    let bounce=mix(body,hit.rgb*exposure*tint,spec);
    c=mix(c,mix(bounce,whitecap,foam),coverage);
 }
 // ---- Output: tone map, distant afterglow, planar mirror blend.
 var value=tonemap(fog(c,s.p)).rgb;
 let off=length(ray.xz);
 if afterglow() && off>23500. {
    let rd=-v;
    if g.atmosphere.x<=0. && g.climate.x==0. {
       let eye=g.origin.xyz+g.eye.xyz;
       let veil=(1.-smoothstep(.0,.046,abs(rd.y)))*exp(-max(0.,eye.y)*.00144);
       let far=mix(twilight_distance(rd,eye),marine_scatter(rd),.24*veil);
       value=mix(value,tonemap(far).rgb,smoothstep(23500.,34500.,off));
    }
 }
 let baseReflect=select(.163,mix(.062,.19,smoothstep(.18,.84,1.-nv)),g.optics.x>.5);
 let factor=(1.-coverage)*water_reflection_visibility(s.p)*g.atmosphere.w*sat((baseReflect+.72*fres)*(1.-foam)*(1.-.75*smoothstep(.967,.999,shine)*(1.-blocked)));
 return vec4f(mix(value,reflection*mirrorTint*sqrt(exposure),factor),1.);
}
'''

def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()

def once(text, needle, what):
    n = text.count(needle)
    if n != 1:
        raise SystemExit(f"M02: expected 1 x {what}, found {n}")
    return text.index(needle)

def apply(root):
    root = pathlib.Path(root)
    shaders = root / "graphics" / "shaders"
    waves_path, scene_path = shaders / "waves.wgsl", shaders / "scene.wgsl"
    waves, scene = waves_path.read_text(), scene_path.read_text()
    for m in MARKERS:
        if m in waves or m in scene:
            raise SystemExit(f"M02: already applied ({m!r} present)")
    if sha(waves) != WAVES_SHA:
        raise SystemExit("M02: waves.wgsl differs from the frozen input")
    # Lake and river branch of landscape(), part 7.
    a = once(scene, LAKE_START, "lake start")
    b = once(scene, LAKE_END, "lake end") + len(LAKE_END)
    if not a < b or sha(scene[a:b]) != LAKE_SHA:
        raise SystemExit("M02: lake branch differs from the frozen input")
    scene = scene[:a] + NEW_LAKE + scene[b:]
    # Sea section, from the swell envelope to the end of sea_fs (end of file).
    c = once(scene, SEA_START, "sea start")
    if sha(scene[c:]) != SEA_SHA:
        raise SystemExit("M02: sea section differs from the frozen input")
    scene = scene[:c] + NEW_SEA
    # Anchors that native_shaders.rs matches must survive unchanged.
    for anchor in (
        "fn water_shadow(",
        "// Short crests",
        "let shade_lake=mix(select(.26,.115,period_has(PERIOD_LIT_WATER)),1.,light*vis);",
        "let shore=water_radiance(p,mirror_ray,dist)*exposure;",
        "flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false)",
    ):
        once(scene, anchor, f"native anchor {anchor!r}")
    if "packet(" in scene:
        raise SystemExit("M02: scene.wgsl still calls the removed packet()")
    waves_path.write_text(NEW_WAVES)
    scene_path.write_text(scene)
    print(f"M02 applied: {waves_path}, {scene_path}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B patch.py ROOT")
    apply(pathlib.Path(sys.argv[1]))
