// Coordinates remain anchored to the survey, including for the mirrored eye.
const LOW=1660.;
const HIGH=3760.;
fn wind_coord(p:vec3f)->vec3f{
 // Weather can still add an overcast bank. Anchor it to the same map as
 // the two twilight layers, including erosion used by the cockpit.
 if afterglow(){return p*vec3f(.00037,.00064,.00037)+vec3f(0.,42.,3.81);}
 let shear=(p.y-2560.)*.00034;
 let low=marine_drift();
 let drift=vec3f(9.6+shear*5.,.25,-3.2)*g.eye.w-vec3f(low.x,0.,low.y)*1.54;
 return (p+drift)*vec3f(.00037,.00064,.00037)+vec3f(0.,42.,3.81);
}
fn mass(q:vec3f)->f32{return .59*noise3(q)+.26*noise3(q*2.16)+.125*noise3(q*4.48);}
// Band-limit the erosion noise to the length of this ray segment.
// Replace unresolved octaves with their mean, fading before skipping reads.
fn cloud_density(pos:vec3f,ds:f32)->f32{
 if afterglow() && g.climate.x==0. {return 0.;}
 return cloud_core(pos,ds);
}
// The march has already rejected a cloudless twilight; it calls this directly.
fn cloud_core(pos:vec3f,ds:f32)->f32{
 let q=wind_coord(pos);
 let h=(pos.y-LOW)/(HIGH-LOW);
 let bulk=mass(q)-select(.576,.536,at_night())-.285*sq((pos.y-2660.)/958.)+.052*g.climate.x;
 // Conservative bound for the three erosion terms and the curl of
 // the crown. Keep it in sync with the .021 perturbation below.
 if bulk< -.174{return 0.;}
 let b=noise3(q*10.1+vec3f(0.,select(-g.eye.w*.009,0.,afterglow()),0.));
 var curl=.5;
 var grit=.5;
 if ds<360. {curl=mix(noise3(q*23.+b),.5,smoothstep(96.,360.,ds));}
 if ds<172. {grit=mix(noise3(q*53.-curl),.5,smoothstep(48.,172.,ds));}
 let details=.085*b+.051*curl+.027*grit;
 // Hollow, turbulent edges. Larger updrafts have a rounded crown and
 // strings of ragged droplets below, held in the same moving air mass.
 let padding=smoothstep(.27,.68,h)*(1.-smoothstep(.74,.98,h));
 let d=bulk+details-(1.-padding)*.031*(1.-b)+.021*padding*(curl-.5);
 return sat(d*7.8)*smoothstep(.0,.21,h)*(1.-smoothstep(.69,1.,h));
}
fn field(pos:vec3f)->f32{return cloud_density(pos,0.);}
fn sun_visibility(p:vec3f)->f32{
 // Also keeps a negative sun.y out of the division below.
 if no_direct_sun(){return 0.;}
 if p.y>=HIGH{return 1.;}
 let q=wind_coord(p+g.sun.xyz*max(0.,(2600.-p.y)/g.sun.y));
 return 1.-smoothstep(.463,.695,mass(q)+g.climate.x*.052)*(.43+.058*g.climate.x);
}
fn interval(y:f32,dy:f32,max_dist:f32)->vec2f{
 let inv=select(-1.,1.,dy>=0.)/max(.00001,abs(dy));
 let a=(LOW-y)*inv;let b=(HIGH-y)*inv;
 return vec2f(max(0.,min(a,b)),min(max(a,b),max_dist));
}
// Terms of density_color that depend only on the ray and the frame. The
// march evaluates them once per ray instead of at every lit sample.
struct CloudRay{forward:f32,silver:f32,rim:vec3f,key:vec3f,wet:f32}
fn cloud_ray(sun:f32)->CloudRay{
 var r=CloudRay(0.,0.,vec3f(0.),vec3f(0.),sat(.5*g.climate.x));
 if at_night(){return r;}
 r.forward=.56+pow(sun,7.)*.93+pow(sun,32.)*1.76;
 r.silver=pow(sun,28.);
 if sunset(){
    r.rim=mix(vec3f(.66,.221,.243),vec3f(1.19,.515,.223),sq(sq(sun)));
 }else{
    r.key=sunColor()*mix(vec3f(1.26,.71,.40),vec3f(1.),g.sun.w);
 }
 return r;
}
fn density_color(pl:vec3f,den:f32,sun:f32,ds:f32)->vec3f{return cloud_tint(pl,den,ds,cloud_ray(sun));}
fn cloud_tint(pl:vec3f,den:f32,ds:f32,r:CloudRay)->vec3f{
 let k=sat((pl.y-1770.)*.00056);
 let wet=r.wet;
 if at_night(){
    // Cloud-base light pollution is fixed to the map, not the view or wind.
    let glow=city_halo(pl.xz);
    let lower=(1.-smoothstep(.14,.78,k))*(.54+.46*den);
    return NIGHT_CLOUD*(.75+.54*k)+CITY_UPLIGHT*glow*lower;
 }
 let qa=wind_coord(pl+g.sun.xyz*107.);
 let qb=wind_coord(pl+g.sun.xyz*415.);
 // The third octave spans about 350 m vertically. Filter it out of
 // the sun probe on long segments, retaining its expected contribution.
 var nearMass=.59*noise3(qa)+.26*noise3(qa*2.16)+.0625;
 if ds<205. {nearMass+=.125*(noise3(qa*4.48)-.5)*(1.-smoothstep(85.,205.,ds));}
 let a=sat((nearMass-.483+.102*wet-.285*sq((pl.y-2660.)/958.))*7.4);
 // At 415 m, the reflected sky footprint spans many fine noise cells.
 // Keep their mean density for the water pass and full detail overhead.
 var far=.59*noise3(qb)+.1925;
 if g.origin.w<.5 && ds<520. {
   far+=(1.-smoothstep(180.,520.,ds))*(.26*noise3(qb*2.16)+.125*noise3(qb*4.48)-.1925);
 }
 let b=sat((far-.466+.102*wet)*5.);
 let direct=exp(-1.84*a-1.06*b);
 let edge=sat(.49+(den-a)*.67);
 let skylight=mix(vec3f(.067,.094,.145),vec3f(.37,.469,.575),k)*(1.-.19*wet);
 let multiple=exp(-.46*a-.26*b);
 let silver=r.silver*edge*(1.-smoothstep(.19,.91,den));
 let under=1.-smoothstep(.05,.53,k);
 let scattered=skylight*(.81+.19*multiple)+vec3f(.026,.037,.049)*under;
 if sunset(){
    let base=mix(vec3f(.058,.038,.098),vec3f(.209,.141,.261),k);
    let shade=base*(.65+.35*multiple)+vec3f(.038,.012,.030)*under;
    // Twilight: only cloud above its own horizon sees the sun.
    let reach=select(1.,tw_sun_reach(pl),afterglow());
    let lit=(direct*(.36+.60*edge)*r.forward+.092*edge+.36*silver)*reach;
    return mix(shade+r.rim*lit,scattered*vec3f(.83,.75,.9)+r.rim*lit*.35,wet);
 }
 return scattered+r.key*(.169*multiple+direct*(.56+.63*edge)*r.forward+.142*edge+.48*silver);
}
// Non-uniform ray intervals concentrate samples close to the eye inside the layer.
// RGB stores premultiplied in-scattering. A stores residual transmittance.
fn volume(p:vec3f,rd:vec3f,span:vec2f,seed:f32,n:f32)->vec4f{
 return cloud_march(p,rd,span,seed,n,false,vec3f(0.));
}
// known=true passes skyBase(rd) as sky. Otherwise the distant sky is
// evaluated at the first lit sample that blends towards it (t>3700 m); a
// zero blend weight returns the cloud light unchanged, as mix() did.
fn cloud_march(p:vec3f,rd:vec3f,span:vec2f,seed:f32,n:f32,known:bool,sky:vec3f)->vec4f{
 if span.y<=span.x || (afterglow() && g.climate.x==0.) {return vec4f(0.,0.,0.,1.);}
 let ray=cloud_ray(sat(dot(rd,g.sun.xyz)));
 var distant=sky;
 var ready=known;
 var trans=1.;var inscatter=vec3f(0.);
 var a=span.x;
 // Only the last interval grows as the sample count crosses an integer.
 // Existing samples move continuously through the cloud-base transition.
 // Retain the first 38% of the samples verbatim. Increase the
 // interval gradually after that, with no jump at the transition.
 let budget=1.-.21*smoothstep(1800.,6200.,span.y-span.x);
 let count=i32(ceil(n*budget));
 for(var i=1;i<=count;i++){
   let t0=min(f32(i)/n,budget);
   let u=min(1.,t0+(1.-budget)*sq(max(0.,t0-.38)/(budget-.38)));
   let b=mix(span.x,span.y,u*(.18+u*.82));
   let t=mix(a,b,seed);
   let pl=p+rd*t;
   let den=cloud_core(pl,b-a);
   if den>.0005{
     var lighting=cloud_tint(pl,den,b-a,ray);
     let fade=smoothstep(3700.,23800.,t)*.91;
     if fade>0.{
       if !ready{distant=skyBase(rd);ready=true;}
       lighting=mix(lighting,distant,fade);
     }
     let alpha=1.-exp(-den*(b-a)*.00425);
     inscatter+=lighting*trans*alpha;
     trans*=1.-alpha;
     if trans<.009{break;}
   }
   a=b;
 }
 return vec4f(inscatter,trans);
}
fn ray_direction(uv:vec2f)->vec3f{
 let h=g.inv*vec4f(uv,.5,1.);
 return normalize(h.xyz/h.w-g.eye.xyz);
}
@fragment fn cloud_fs(in:Quad)->@location(0) vec4f{
 let rd=ray_direction(in.uv);
 let p=g.eye.xyz+g.origin.xyz;
 let jitter=fract(52.982*fract(dot(in.clip.xy,vec2f(.06711056,.00583715))));
 let climb=smoothstep(1420.,1850.,p.y);
 let steps=select(29.+20.*climb,23.+15.*climb,g.optics.y>.5);
 return volume(p,rd,interval(p.y,rd.y,35600.),.5+(jitter-.5)*.43,steps);
}
fn sky_lookup(uv:vec2f)->vec4f{
 let pad=.51/vec2f(textureDimensions(sky_volume));
 return textureSampleLevel(sky_volume,repeat_samp,clamp(uv,pad,1.-pad),0.);
}
fn aerial_clouds(c:vec3f,p:vec3f,ray:vec3f)->vec3f{
 let eye=g.origin.xyz+g.eye.xyz;
 let y=g.origin.y+p.y;
 if g.origin.w>.5 || max(eye.y,y)<LOW || min(eye.y,y)>HIGH{return c;}
 let rd=normalize(ray);
 let span=interval(eye.y,rd.y,35600.);
 let limit=length(ray);
 if limit<=span.x{return c;}
 var fogbank=vec4f(0.,0.,0.,1.);
 if limit<span.y{
   // Stop at solid surfaces, including mountain peaks embedded in a cloud.
   fogbank=volume(eye,rd,vec2f(span.x,limit),.5,12);
 }else{
   let clip=g.vp*vec4f(p,1.);
   fogbank=sky_lookup(clip.xy/clip.w*vec2f(.5,-.5)+.5);
 }
 return c*fogbank.a+fogbank.rgb;
}
@fragment fn sky_fs(in:Quad)->@location(0) vec4f{
 let rd=ray_direction(in.uv);let p=g.eye.xyz+g.origin.xyz;
 let sun=sat(dot(rd,g.sun.xyz));
 // One horizon colour for the twilight sheets and the final veil.
 let scatter=marine_scatter(rd);
 var base=vec3f(0.);
 if afterglow(){base=twilight_view(p,rd,scatter);}else{base=sky_open(rd);}
 var col=base;
 if at_night() && rd.y>.004 {
    let phase=sat(dot(rd,MOON));
    col+=vec3f(.65,.79,1.)*moon_strength()*(1.58*smoothstep(.999937,.999985,phase)+.078*pow(phase,570.));
    let dir=rd.xz/(rd.y+.15);
    let uv=dir*640.;
    let star=smoothstep(.995,1.,noise(floor(uv)))*sq(sat(1.-length(fract(uv)-.5)*2.));
    let deck=p.xz+rd.xz*max(0.,1200.-p.y)/max(rd.y,.035);
    let veil=fbm((deck-marine_drift())*.00052);
    let haze=smoothstep(.36,.72,veil)*city_halo(deck)*smoothstep(.01,.19,rd.y)*(1.-smoothstep(600.,1200.,p.y));
    col+=vec3f(.18,.24,.31)*star*smoothstep(.15,.44,rd.y)*(1.-sat(g.climate.x));
    col+=CITY_UPLIGHT*.43*haze;
 }else if rd.y>.004 && !afterglow() {
    // Twilight replaces this view-anchored cirrus with the map-fixed sheets.
    let u=p.xz*.00014+rd.xz/(rd.y+.39)*1.24;
    let stretch=rotate(u,.28);
    let high=fbm(stretch*vec2f(2.,8.3));
    let feather=noise(stretch*vec2f(11.,43.)+high*2.85);
    let cirrus=smoothstep(.376,.809,high+.125*(feather-.5))*smoothstep(.003,.22,rd.y);
    let highTint=select(mix(vec3f(.15,.079,.06),vec3f(.093,.115,.128),g.sun.w),vec3f(.102,.033,.084),sunset());
    col+=highTint*cirrus;
    col+=vec3f(.021,.013,.004)*pow(sun,12.)*cirrus;
 }
 col+=sunColor()*(smoothstep(.999932,.999956,sun)*8.+pow(sun,6300.)*2.);
 var layer=vec4f(0.,0.,0.,1.);
 if g.origin.w>.5 {
   // Ripple blur and distance fog remove fine sky detail in water.
   // The march reuses this pixel's sky instead of evaluating it again.
   let detail=select(10.,8.,g.optics.y>.5);
   layer=cloud_march(p,rd,interval(p.y,rd.y,35600.),.5,detail,true,base);
 }else{
   layer=sky_lookup(in.uv*vec2f(.5,-.5)+.5);
 }
 let veil=(1.-smoothstep(.0,.046+.083*g.climate.x,abs(rd.y)))*exp(-max(0.,p.y)*.00144);
 let coverage=mix(select(.66,.24,afterglow()),.997,sat(g.climate.x));
 let limit=g.atmosphere.x;
 let blanket=select(0.,1.-smoothstep(.015,.185+min(1.,max(0.,p.y)/max(1.,limit)),rd.y),limit>0.);
 // Alpha 0 marks open sky in the planar mirror only (sea_fs reads it as
 // "nothing blocks this reflection"). Mirror geometry and the main view
 // keep alpha 1; every mirror pipeline writes without blending.
 let mirrorSky=select(1.,0.,g.origin.w>.5);
 return vec4f(tonemap(mix(col*layer.a+layer.rgb,scatter,max(coverage*veil,blanket))).rgb,mirrorSky);
}
