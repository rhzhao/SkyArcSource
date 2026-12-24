// Shared with the offline GPU probe. Eight 0.7.4 carriers and the coordinate Jacobian.
fn packet(p:vec2f,t:f32,amplitude:vec4f,kx:vec4f,kz:vec4f,phase:vec4f)->vec3f{
 let theta=kx*p.x+kz*p.y-sqrt(9.81*sqrt(kx*kx+kz*kz))*t+phase;
 let s=sin(theta);let d=amplitude*cos(theta)*(1.+.44*s);
 return vec3f(dot(amplitude,s+.22*(s*s-.5)),dot(d,kx),dot(d,kz));
}
fn swell(xz:vec2f,t:f32)->vec3f{
 let u=dot(xz,vec2f(.009,-.018))+.114*t;
 let v=dot(xz,vec2f(.029,.013))-.193*t;
 let p=xz+vec2f(7.2*sin(u)+2.3*cos(v),4.8*sin(v)-5.3*cos(u));
 let h=packet(p,t,vec4f(.382,.222,.153,.091),vec4f(.070,.098,.137,.178),vec4f(.032,.027,-.024,.115),vec4f(0.,1.36,3.41,5.235))+
       packet(p,t,vec4f(.041,.037,.026,.018),vec4f(-.066,.240,.169,.045),vec4f(.132,.042,-.133,.203),vec4f(4.68,1.1,2.65,3.92));
 let a=7.2*h.y*cos(u)+5.3*h.z*sin(u);
 let b=4.8*h.z*cos(v)-2.3*h.y*sin(v);
 return vec3f(h.x,h.y+.009*a+.029*b,h.z-.018*a+.013*b)*(2.49/1.11);
}
struct Globals {
 vp:mat4x4f, inv:mat4x4f, body:mat4x4f, light:mat4x4f,district:mat4x4f,
 eye:vec4f, origin:vec4f, sun:vec4f, controls:vec4f, tail:vec4f, flap:vec4f, power:vec4f, gear:vec4f,
 size:vec4f, direction:vec4f, pavement:array<vec4f,3>, flight:vec4f, panel:vec4f, engine:vec4f, seat:vec4f,
 page:vec4f,system:vec4f,tanks:vec4f,pulse:vec4f,aero:vec4f,climate:vec4f,optics:vec4f,atmosphere:vec4f,canopy_origin:vec4f, parallel_field:vec4f,
}
@group(0) @binding(0) var<uniform> g:Globals;
@group(0) @binding(1) var noise_tex:texture_2d<f32>;
@group(0) @binding(2) var repeat_samp:sampler;
@group(0) @binding(3) var height_tex:texture_2d<f32>;
@group(0) @binding(4) var letters:texture_2d<f32>;
@group(0) @binding(5) var grove_atlas:texture_2d<f32>;
@group(1) @binding(0) var shadow_tex:texture_depth_2d;
@group(1) @binding(1) var shadow_sampler:sampler_comparison;
@group(1) @binding(2) var sky_volume:texture_2d<f32>;
@group(1) @binding(3) var district_depth:texture_depth_2d;
struct MeshIn{@location(0) p:vec3f,@location(1) n:vec3f,@location(2) c:vec4f,@location(3) part:f32}
struct Surface{
 @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,
 @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32, @location(5) occlusion:vec2f
}
fn rotate(v:vec2f,a:f32)->vec2f{return vec2f(cos(a)*v.x-sin(a)*v.y,sin(a)*v.x+cos(a)*v.y);}
const PI=3.14159265;
fn sat(v:f32)->f32{return clamp(v,0.,1.);}
fn sq(v:f32)->f32{return v*v;}
fn noise(p:vec2f)->f32{
 let i=floor(p);let v=fract(p);
 return textureSampleLevel(noise_tex,repeat_samp,(i+v*v*(3.-2.*v)+0.5)/256.,0.).r;
}
fn noise3(p:vec3f)->f32{
 let i=floor(p);let f=fract(p);let a=f*f*(3.-2.*f);
 let u=i.xy+vec2f(37.,17.)*i.z+a.xy+0.5;
 let v=textureSampleLevel(noise_tex,repeat_samp,u/256.,0.).rg;
 return mix(v.x,v.y,a.z);
}
fn hash(n:f32)->f32{return fract(sin(n*87.229+0.387)*18436.67);}
fn fbm(p:vec2f)->f32{
 let r=mat2x2f(1.58,1.29,-1.29,1.58);
 var u=p;var s=0.;var k=0.53;
 for(var i=0;i<5;i++){s+=k*noise(u);u=r*u+1.43;k*=0.5;}
 return s;
}
fn bed(xz:vec2f)->f32{
 let edge=f32(textureDimensions(height_tex,0).x-1u);
 let uv=clamp(xz*(edge/49152.)+.5*edge,vec2f(0.),vec2f(edge-.001));
 let m=vec2i(uv);let d=fract(uv);
 let a=textureLoad(height_tex,m,0).r;let b=textureLoad(height_tex,m+vec2i(1,0),0).r;
 let c=textureLoad(height_tex,m+vec2i(0,1),0).r;let e=textureLoad(height_tex,m+vec2i(1),0).r;
 return select(a+(b-a)*d.x+(c-a)*d.y,e+(c-e)*(1.-d.x)+(b-e)*(1.-d.y),d.x+d.y>1.);
}
fn district_shadow(p:vec3f)->f32{
 // No direct sun (night or twilight): never sample the solar depth map.
 if no_direct_sun(){return 1.;}
 if g.optics.x>.5{return 1.;}
 let v=g.district*vec4f(p,1.);
 let uv=v.xy*vec2f(.5,-.5)+.5;
 let edge=max(abs(uv.x-.5),abs(uv.y-.5));
 if edge>.498||v.z<=0.||v.z>=1.{return 1.;}
 let visibility=textureSampleCompareLevel(district_depth,shadow_sampler,uv,v.z-.00049);
 return mix(.26+.74*visibility,1.,smoothstep(.424,.495,edge));
}
fn tonemap(c:vec3f)->vec4f{
 let x=max(vec3f(.0),c*1.02);
 return vec4f(clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),vec3f(.0),vec3f(1.)),1.);
}
// g.sun.w is the time channel. Keep the basis finite for projection math.
// The last light uses the existing low-sun buffers and cloud march.
// Build157 period switches, packed by world/lighting/period.rs (Look::bits)
// into canopy_origin.w.
const PERIOD_PURPLE_SKY=1u;
const PERIOD_LIT_WATER=2u;
const PERIOD_COAST_SPRAY=4u;
const PERIOD_SUNSET_RIDGES=8u;
const PERIOD_STRONG_WAVES=16u;
fn period_has(bit:u32)->bool{return (u32(g.canopy_origin.w)&bit)!=0u;}
fn sunset()->bool{return period_has(PERIOD_PURPLE_SKY);}
fn late_fill()->vec3f{
 return mix(vec3f(1.),vec3f(.81,.66,1.08),g.atmosphere.y*(1.-.40*sat(g.climate.x)));
}
// Twilight (slot 2, sunset bit, sun.w=0, sun about -2.1 deg) is not night.
// native_shaders.rs matches this exact line for night.metal.
fn at_night()->bool {return g.sun.w==0.&&!sunset();}
// Direct sun, its shadows and its specular highlight are off at night and
// in twilight. g.sun.xyz remains the scattering direction.
fn no_direct_sun()->bool{return g.sun.w<=0.;}
fn afterglow()->bool{return sunset()&&no_direct_sun();}
// Warm light from the same street network reaches both cloud layers.
// Keep a weak blue component so midnight cloud shadows remain blue.
// One celestial direction for the disc, ice, water and canopy.
const MOON=vec3f(-.48,.60,-.64);
fn moon_strength()->f32{return 1.-.84*sat(g.climate.x*.76);}
fn twilight()->f32{
 return select(0.,1.-.78*sat(g.climate.x),g.sun.w>0.&&g.sun.w<.5);
}
const NIGHT_CLOUD=vec3f(.005,.011,.031);
const CITY_UPLIGHT=vec3f(.145,.078,.012);
fn city_halo(p:vec2f)->f32{
 let core=(p-vec2f(2250.,-2970.))*vec2f(.00030,.00023);
 let port=(p-vec2f(1010.,6200.))*vec2f(.00049,.00034);
 return exp2(-dot(core,core))+.46*exp2(-dot(port,port));
}
fn sunColor()->vec3f{
 if no_direct_sun(){return vec3f(0.);}
 let dry=select(mix(vec3f(1.,.592,.303),vec3f(1.05,.959,.833),g.sun.w),vec3f(1.08,.465,.216),sunset());
 return dry*(1.-.105*g.climate.x-.16*sat(g.climate.x-1.));
}
fn horizon()->vec3f{
 if at_night(){return vec3f(.008,.017,.042);}
 if sunset(){return mix(vec3f(.205,.137,.260),vec3f(.168,.142,.191),sat(g.climate.x*.46));}
 let clear=mix(vec3f(.49,.339,.241),vec3f(.399,.528,.682),g.sun.w);
 let overcast=mix(vec3f(.287,.237,.216),vec3f(.336,.407,.462),g.sun.w);
 return mix(clear,overcast,sat(g.climate.x*.46));
}
// Metres of horizontal advection, accumulated at the fixed flight tick.
// Multiplying instantaneous gusts by elapsed time would jump the entire
// bank when weather changes. The reflected eye uses the same displacement.
fn marine_drift()->vec2f{return g.optics.zw;}
fn marine_scatter(rd:vec3f)->vec3f{
 let phase=sat(dot(rd,g.sun.xyz));
 let aligned=sq(sq(phase));
 if sunset(){
    return vec3f(.091,.090,.174)+vec3f(.235,.101,.044)*aligned*(.32+.68*aligned)*(1.-.8*sat(g.climate.x*.5));
 }
 return horizon()*vec3f(.80,.853,.914)+sunColor()*aligned*(.043+.13*aligned);
}
// ---- Twilight (sun centre about -2.1 deg, no direct sun) ------------------
// Sky bands by azimuth from the sun: sunward orange band, side lavender,
// antisolar Earth shadow with the Venus belt above it, cool zenith.
fn twilight_sky(rd:vec3f)->vec3f{
 let y=max(rd.y,0.);
 let az=dot(rd.xz,normalize(g.sun.xz));
 let fwd=sat(az);
 let back=sat(-az);
 let dep=max(-g.sun.y,0.);
 let moist=sat(g.climate.x*.5);
 let haze=moist*(1.-smoothstep(2300.,4200.,g.origin.y+g.eye.y));
 let zenith=mix(vec3f(.060,.054,.160),vec3f(.030,.034,.112),smoothstep(.30,.96,y));
 var c=mix(horizon()*.80,zenith,1.-exp(-y*5.4));
 c+=vec3f(.52,.150,.026)*exp(-y*30.)*fwd*fwd*fwd;
 c+=vec3f(.30,.118,.052)*exp(-sq((y-.055)*15.))*fwd*fwd;
 c+=vec3f(.150,.058,.074)*exp(-sq((y-.145)*8.5))*fwd*(.4+.6*fwd);
 c+=vec3f(.058,.020,.068)*exp(-sq((y-.29)*5.))*(.35+.65*fwd);
 // The Earth shadow rises with the solar depression.
 let top=.016+.95*dep;
 let reach=smoothstep(.05,.85,back);
 let shadow=1.-smoothstep(top-.014,top+.014,y);
 c=mix(c,vec3f(.050,.060,.106),shadow*reach*.82);
 c+=vec3f(.130,.060,.084)*exp(-sq((y-top-.062)/.048))*reach;
 return mix(c,vec3f(.148,.122,.190),haze*.85);
}
// Twilight cloud field. Implicit and reproducible: every puff and wave patch
// is a pure function of (map id, map seed, algorithm version, layer, integer
// world cell, candidate). Nothing depends on time, camera or floating origin,
// so re-entry, mirrors and reflections sample one field. Changing any of
// these constants regenerates the whole field (invalidate dependent caches).
const TW_MAP_ID=1u;
const TW_MAP_SEED=0x5a17c0deu;
const TW_CLOUD_VERSION=1u;
const TW_HIGH_ALT=8500.;
const TW_MID_ALT=3000.;
const TW_HIGH_CELL=5000.;
const TW_MID_CELL=8000.;
const EARTH_RADIUS=6371000.;
// Integer PCG hash: bit-exact on every backend (no sin()).
fn tw_mix(x:u32)->u32{
 let h=x*747796405u+2891336453u;
 let w=((h>>((h>>28u)+4u))^h)*277803737u;
 return (w>>22u)^w;
}
fn tw_id(layer:u32,cell:vec2i,candidate:u32)->u32{
 var h=tw_mix(TW_MAP_ID^tw_mix(TW_MAP_SEED^tw_mix(TW_CLOUD_VERSION)));
 h=tw_mix(h^layer);
 h=tw_mix(h^bitcast<u32>(cell.x));
 h=tw_mix(h^bitcast<u32>(cell.y));
 return tw_mix(h^candidate);
}
fn tw_rand(id:u32,k:u32)->f32{return f32(tw_mix(id+k*0x68e31da4u)>>8u)*(1./16777216.);}
// Sun visibility at a world point from its own horizon (small-angle sphere,
// no refraction). About 4.28 km above the map origin at -2.1 deg.
fn tw_sun_reach(p:vec3f)->f32{
 let dep=-g.sun.y-dot(p.xz,normalize(g.sun.xz))/EARTH_RADIUS;
 return smoothstep(-.0046,.0046,sqrt(2.*max(p.y,0.)/EARTH_RADIUS)-dep);
}
// Approximate pixel footprint on a horizontal sheet, in metres.
fn tw_footprint(t:f32,rd:vec3f)->f32{return t*1.1/max(g.size.y,240.)/max(abs(rd.y),.06);}
// High layer, 8.5 km: scattered thin puffs with fibrous edges, open sky between.
// Max extent (4.7 km) < cell size, so the 3x3 neighbourhood is complete.
fn tw_high(w:vec2f,blur:f32)->f32{
 let base=vec2i(floor(w/TW_HIGH_CELL));
 let s=rotate(w,-.47);
 let fiber=mix(.5,noise(s*vec2f(1./2600.,1./210.)),1.-smoothstep(90.,420.,blur));
 let tuft=noise(s*vec2f(1./900.,1./520.)+17.3);
 var d=0.;
 for(var j=-1;j<=1;j++){
  for(var i=-1;i<=1;i++){
   let cell=base+vec2i(i,j);
   let id=tw_id(1u,cell,0u);
   if tw_rand(id,0u)>.52{continue;}
   let center=(vec2f(cell)+vec2f(tw_rand(id,1u),tw_rand(id,2u)))*TW_HIGH_CELL;
   let major=1300.+2100.*tw_rand(id,3u);
   let minor=major/(1.4+2.6*tw_rand(id,4u));
   let q=rotate(w-center,-(.47+.8*(tw_rand(id,5u)-.5)));
   let r=length(q/vec2f(major,minor))+.42*(tuft-.5)+.30*(fiber-.5);
   d=max(d,(.30+.52*tw_rand(id,6u))*(1.-smoothstep(.38,1.,r))*(.62+.38*fiber));
  }
 }
 return d;
}
// Middle layer, 3 km: local patches 2-6 km across cut into parallel wave
// bands (0.35-1 km), bent, broken and soft-edged. Unresolved bands fade to
// their mean so distant patches keep their average transmittance.
fn tw_mid(w:vec2f,blur:f32)->f32{
 let base=vec2i(floor(w/TW_MID_CELL));
 let bend=noise(w*.00041+vec2f(5.1,9.7))-.5;
 let rim=noise(w*.00105+vec2f(31.,2.))-.5;
 var d=0.;
 for(var j=-1;j<=1;j++){
  for(var i=-1;i<=1;i++){
   let cell=base+vec2i(i,j);
   let id=tw_id(2u,cell,0u);
   if tw_rand(id,0u)>.46{continue;}
   let center=(vec2f(cell)+vec2f(tw_rand(id,1u),tw_rand(id,2u)))*TW_MID_CELL;
   let radius=1000.+2000.*tw_rand(id,3u);
   let q=rotate(w-center,-6.2831853*tw_rand(id,5u));
   let r=length(q/vec2f(radius,radius*(1.+.6*tw_rand(id,4u))));
   if r>1.25{continue;}
   let lambda=350.+650.*tw_rand(id,6u);
   let phase=(q.x+1.3*lambda*bend)/lambda+tw_rand(id,7u);
   let resolve=smoothstep(.22,.62,blur/lambda);
   let breaks=smoothstep(.30,.60,noise(vec2f(q.y/560.,phase*.9)+200.*tw_rand(id,8u)));
   let stripe=smoothstep(.34,.80,.5+.5*cos(6.2831853*phase))*breaks;
   let mask=1.-smoothstep(.48,1.,r+.38*rim);
   d=max(d,(.55+.30*tw_rand(id,9u))*mix(stripe,.30,resolve)*mask);
  }
 }
 return d;
}
fn tw_sheet(c:vec3f,eye:vec3f,rd:vec3f,limit:f32,high:bool)->vec3f{
 let alt=select(TW_MID_ALT,TW_HIGH_ALT,high);
 let t=(alt-eye.y)/(select(-1.,1.,rd.y>=0.)*max(abs(rd.y),.00001));
 let far=select(vec2f(24000.,52000.),vec2f(42000.,88000.),high);
 if t<=0.||t>=limit||t>=far.y{return c;}
 let w=eye.xz+rd.xz*t;
 let blur=tw_footprint(t,rd);
 var dens=0.;
 if high{dens=tw_high(w,blur);}else{dens=tw_mid(w,blur);}
 let alpha=dens*(1.-smoothstep(far.x,far.y,t));
 if alpha<.002{return c;}
 // High cloud keeps a pink-gold rim where it still sees the sun; the
 // middle layer is mostly lit by the violet sky (cool belly).
 let lit=tw_sun_reach(vec3f(w.x,alt,w.y))*(1.-.62*sat(g.climate.x*.5));
 let phase=sat(dot(rd,g.sun.xyz));
 let thin=1.-smoothstep(.12,.68,dens);
 let shade=select(vec3f(.074,.060,.132),vec3f(.118,.090,.156),high);
 let warm=mix(vec3f(.64,.24,.27),vec3f(.90,.47,.23),sq(sq(phase)));
 let light=shade*(.86+.14*thin)+warm*lit*(.30+.42*thin)*(.55+.95*phase*phase*phase);
 return mix(c,mix(light,marine_scatter(rd),.75*(1.-exp(-t/46000.))),alpha);
}
// Both sheets along one ray, farther sheet first. limit clips at a surface.
fn twilight_clouds(c:vec3f,eye:vec3f,rd:vec3f,limit:f32)->vec3f{
 if eye.y<(TW_MID_ALT+TW_HIGH_ALT)*.5{
   return tw_sheet(tw_sheet(c,eye,rd,limit,true),eye,rd,limit,false);
 }
 return tw_sheet(tw_sheet(c,eye,rd,limit,false),eye,rd,limit,true);
}
// Geometry path: the same sheets in front of a surface (peaks, look-down).
fn twilight_veil(c:vec3f,ray:vec3f,d:f32)->vec3f{
 if !afterglow(){return c;}
 return twilight_clouds(c,g.origin.xyz+g.eye.xyz,ray/d,d);
}
fn skyBase(rd:vec3f)->vec3f{
 if at_night(){
    let y=max(0.,rd.y);
    let air=exp(-5.2*y);
    return mix(vec3f(.002,.0055,.019),horizon(),air);
 }
 let a=sat(dot(rd,g.sun.xyz));
 let y=max(rd.y,0.);
 let clear=mix(vec3f(.024,.096,.202),vec3f(.015,.094,.295),g.sun.w);
 let moist=sat(g.climate.x*.5);
 let above=smoothstep(2300.,4200.,g.origin.y+g.eye.y);
 if afterglow(){
    return twilight_clouds(twilight_sky(rd),g.origin.xyz+g.eye.xyz,rd,1e9);
 }
 if sunset(){
    // Warm horizon in the solar direction only. Keep the antisolar belt
    // distinct from the cooler atmosphere directly above the viewer.
    let haze=moist*(1.-above);
    let violet=mix(vec3f(.063,.052,.180),vec3f(.042,.032,.121),smoothstep(.31,.94,y));
    let belt=mix(horizon(),violet,1.-exp(-y*5.7));
    let rose=vec3f(.075,.019,.027)*exp(-sq((y-.115)*7.4));
    let glow=vec3f(.55,.187,.036)*pow(a,6.)*exp(-y*3.2);
    let disc=sunColor()*(.295*pow(a,23.)+.65*pow(a,162.)+1.22*pow(a,920.));
    return mix(belt+rose+glow+disc,vec3f(.155,.127,.196)+.24*disc,haze*.88);
 }
 let zenith=mix(clear,vec3f(.136,.206,.303),moist*(1.-above));
 var c=mix(horizon(),zenith,1.-exp(-y*mix(6.2,3.6,moist)));
 c+=sunColor()*(.166*pow(a,4.)+.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.));
 return c;
}
// Integrate the visible chord through a wind-blown ellipsoid of spray.
// Clip at the first surface so spray never shows through a foreground ridge.
fn plunge_mist(c:vec3f,eye:vec3f,rd:vec3f,d:f32)->vec3f {
 var pools=array<vec4f,3>(vec4f(9010.,907.,-4660.,92.),vec4f(5058.,863.,-7276.,65.),vec4f(5625.,502.,-4142.,72.));
 let pivot=pools[select(select(2,1,eye.z< -5710.),0,eye.x>7300.)];
 let q=eye-pivot.xyz;
 if dot(q,q)>1260000.{return c;}
 let inv=1./vec3f(98.,55.,pivot.w*1.27);
 let axis=rd*inv;
 let origin=q*inv;
 let norm=dot(axis,axis);
 let mid=-dot(origin,axis)/norm;
 let closest=origin+mid*axis;
 let delta=1.-dot(closest,closest);
 if delta<=0.{return c;}
 let radius=sqrt(delta/norm);
 let enter=max(0.,mid-radius);
 let leave=min(d,mid+radius);
 if enter>=leave{return c;}
 let uv=(q+rd*(enter+leave)*.5)*.049+vec3f(.47,-.58,.17)*g.eye.w;
 let plume=noise3(uv)*.67+noise3(uv*2.4)*.33;
 let scatter=(1.-exp(-.017*(leave-enter)*delta))*(.26+.74*plume);
 return mix(c,vec3f(.52,.64,.7)*(.49+.51*g.sun.w),scatter);
}
fn fog(c:vec3f,p:vec3f)->vec3f{
 let ray=p-g.eye.xyz;
 let d=max(.01,length(ray));
 let rd=ray/d;
 let h0=max(0.,g.origin.y+g.eye.y);
 let h1=max(0.,g.origin.y+p.y);
 let h=(h0+h1)*.5;
 let sea=sat(g.climate.x);
 let storm=sat(g.climate.x-1.);
 // Always integrate from the lower endpoint. This keeps a nearly horizontal
 // ray and a ray entering the marine layer from above numerically stable.
 let falloff=1./(435.-sea*260.+storm*170.);
 let slope=abs(h1-h0)*falloff;
 let path=exp(-min(h0,h1)*falloff)*select((1.-exp(-slope))/max(slope,.002),1.-.5*slope,slope<.002);
 var extinction=.000051+sea*.00033+storm*.00047;
 if sea>.01 && min(h0,h1)<1080.{
   let uv=g.origin.xz+(g.eye.xz+p.xz)*.5-marine_drift();
   let bank=.71+.39*noise(uv*.00092)+.20*noise(uv*.0024);
   extinction*=mix(1.,bank,sea);
 }
 let clear=(.000032+.000012*sea+.000043*storm)*exp(-h*.00015);
 // Lift only the distant clear-air veil. Leave coastal fog and storms intact.
 let reach=1.-.26*(1.-sea)*smoothstep(1500.,9200.,d);
 // Additional haze never clears a weather bank. Contrast drops to 2% at
 // the selected range; the last third fades into the same sky as culled tiles.
 let v=g.atmosphere.x;
 let ratio=select(0.,d/max(v,1.),v>0.);
 let attenuation=max(d*(clear+path*extinction)*reach,3.912*ratio);
 let hue=marine_scatter(rd);
 let transmittance=exp(-attenuation)*(1.-smoothstep(.96,1.32,ratio));
 if transmittance<.002{return twilight_veil(hue,ray,d);}
 let eye=g.origin.xyz+g.eye.xyz;
 var shaded=c;
 if eye.x>3800. && eye.x<10300. && eye.z< -2700. && eye.z> -8500. {
   shaded=plunge_mist(c,eye,rd,d);
 }
 return twilight_veil(aerial_clouds(mix(hue,shaded,transmittance),p,ray),ray,d);
}
struct Quad { @builtin(position) clip:vec4f,@location(0) uv:vec2f }
@vertex fn sky_vs(@builtin(vertex_index) i:u32)->Quad{
 let xy=vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.;
 return Quad(vec4f(xy,0.,1.),xy);
}

// Coordinates remain anchored to the survey, including for the mirrored eye.
const LOW=1660.;
const HIGH=3760.;
fn wind_coord(p:vec3f)->vec3f{
 let shear=(p.y-2560.)*.00034;
 let low=marine_drift();
 let drift=vec3f(9.6+shear*5.,.25,-3.2)*g.eye.w-vec3f(low.x,0.,low.y)*1.54;
 return (p+drift)*vec3f(.00037,.00064,.00037)+vec3f(0.,42.,3.81);
}
fn mass(q:vec3f)->f32{return .59*noise3(q)+.26*noise3(q*2.16)+.125*noise3(q*4.48);}
// Band-limit the erosion noise to the length of this ray segment.
// Replace unresolved octaves with their mean, fading before skipping reads.
fn cloud_density(pos:vec3f,ds:f32)->f32{
 let q=wind_coord(pos);
 let h=(pos.y-LOW)/(HIGH-LOW);
 let bulk=mass(q)-select(.576,.536,at_night())-.285*sq((pos.y-2660.)/958.)+.052*g.climate.x;
 // Conservative bound for the three erosion terms and the curl of
 // the crown. Keep it in sync with the .021 perturbation below.
 if bulk< -.174{return 0.;}
 let b=noise3(q*10.1+vec3f(0.,-g.eye.w*.009,0.));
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
fn density_color(pl:vec3f,den:f32,sun:f32,ds:f32)->vec3f{
 let k=sat((pl.y-1770.)*.00056);
 let wet=sat(.5*g.climate.x);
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
 let forward=.56+pow(sun,7.)*.93+pow(sun,32.)*1.76;
 let multiple=exp(-.46*a-.26*b);
 let silver=pow(sun,28.)*edge*(1.-smoothstep(.19,.91,den));
 let under=1.-smoothstep(.05,.53,k);
 let scattered=skylight*(.81+.19*multiple)+vec3f(.026,.037,.049)*under;
 if sunset(){
    let base=mix(vec3f(.058,.038,.098),vec3f(.209,.141,.261),k);
    let shade=base*(.65+.35*multiple)+vec3f(.038,.012,.030)*under;
    let rim=mix(vec3f(.66,.221,.243),vec3f(1.19,.515,.223),sq(sq(sun)));
    // Twilight: only cloud above its own horizon sees the sun.
    let reach=select(1.,tw_sun_reach(pl),afterglow());
    let lit=(direct*(.36+.60*edge)*forward+.092*edge+.36*silver)*reach;
    return mix(shade+rim*lit,scattered*vec3f(.83,.75,.9)+rim*lit*.35,wet);
 }
 let warm=mix(vec3f(1.26,.71,.40),vec3f(1.),g.sun.w);
 return scattered+sunColor()*warm*(.169*multiple+direct*(.56+.63*edge)*forward+.142*edge+.48*silver);
}
// Non-uniform ray intervals concentrate samples close to the eye inside the layer.
// RGB stores premultiplied in-scattering. A stores residual transmittance.
fn volume(p:vec3f,rd:vec3f,span:vec2f,seed:f32,n:f32)->vec4f{
 if span.y<=span.x{return vec4f(0.,0.,0.,1.);}
 let sun=sat(dot(rd,g.sun.xyz));
 let distant=skyBase(rd);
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
   let den=cloud_density(pl,b-a);
   if den>.0005{
     let lighting=density_color(pl,den,sun,b-a);
     let alpha=1.-exp(-den*(b-a)*.00425);
     inscatter+=mix(lighting,distant,smoothstep(3700.,23800.,t)*.91)*trans*alpha;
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
 var col=skyBase(rd);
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
   let detail=select(10.,8.,g.optics.y>.5);
   layer=volume(p,rd,interval(p.y,rd.y,35600.),.5,detail);
 }else{
   layer=sky_lookup(in.uv*vec2f(.5,-.5)+.5);
 }
 let veil=(1.-smoothstep(.0,.046+.083*g.climate.x,abs(rd.y)))*exp(-max(0.,p.y)*.00144);
 let coverage=mix(.66,.997,sat(g.climate.x));
 let limit=g.atmosphere.x;
 let blanket=select(0.,1.-smoothstep(.015,.185+min(1.,max(0.,p.y)/max(1.,limit)),rd.y),limit>0.);
 // Alpha 0 marks open sky in the planar mirror only (sea_fs reads it as
 // "nothing blocks this reflection"). Mirror geometry and the main view
 // keep alpha 1; every mirror pipeline writes without blending.
 let mirrorSky=select(1.,0.,g.origin.w>.5);
 return vec4f(tonemap(mix(col*layer.a+layer.rgb,marine_scatter(rd),max(coverage*veil,blanket))).rgb,mirrorSky);
}
// Horizon tracing through the triangular survey. The sky contribution is
// replaced, never added twice, by a single diffuse bounce from nearby slopes.
// Integration runs on terrain vertices, not every screen pixel. No history,
// random seed or screen-space edge sampling is involved.
fn slope_albedo(xz:vec2f,height:f32)->vec3f{
 let inland=mix(vec3f(.49,.355,.196),vec3f(.086,.158,.077),smoothstep(1.,19.,height));
 let high=mix(inland,vec3f(.185,.168,.156),smoothstep(720.,1090.,height));
 return mix(high,vec3f(.76,.803,.84),snow_coverage(xz,height));
}
fn terrain_irradiance(p:vec3f,n:vec3f)->vec3f{
 let range=length(p-g.origin.xyz-g.eye.xyz);
 let mobile=g.optics.y>.5;
 let reach=select(4850.,3080.,mobile);
 if at_night() || g.optics.x<.5 || g.origin.w>.5 || range>=reach { return vec3f(0.); }
 // Four world-locked directions. A constant rotation avoids aligning
 // every probe with either axis of the elevation grid.
 var dir=vec2f(.93412,.35696);
 var bounce=vec3f(0.);
 for(var i=0;i<4;i++){
   let first=bed(p.xz+dir*44.);
   let second=bed(p.xz+dir*137.);
   var slope=(first-p.y-1.2)/44.;
   var hit=first; var reachHit=44.;
   let mid=(second-p.y-1.2)/137.;
   if mid>slope{ slope=mid; hit=second; reachHit=137.; }
   if !mobile {
     let third=bed(p.xz+dir*384.);
     let far=(third-p.y-1.2)/384.;
     if far>slope { slope=far; hit=third; reachHit=384.; }
   }
   // Measure the visible solid angle above the receiver tangent.
   // Opposing slopes in a valley displace the brightest part of the sky.
   let rise=dot(n.xz,dir)+n.y*slope;
   let horizon_weight=sat(rise*inverseSqrt(1.+slope*slope));
   let occluded=horizon_weight*horizon_weight;
   let sunlight=sat(g.sun.y-.86*dot(g.sun.xz,dir));
   let returned=slope_albedo(p.xz+dir*reachHit,hit)*(.09+sunlight*sunColor()*.66);
   bounce+=occluded*(returned-vec3f(.144,.194,.232));
   dir=vec2f(-dir.y,dir.x);
 }
 return bounce*.25*(1.-smoothstep(reach*.58,reach,range));
}

fn architectural_surface(part:f32)->bool{
 return part==1. || part==3. || part==3.5 || part==8. || part==9. || part==85.;
}
fn land_radiance(albedo:vec3f,p:vec3f,n:vec3f,dist:f32,sunlit:f32,part:f32,transfer:vec3f)->vec3f{
 // Twilight: every receiver is in the uniform solar umbra. No incidence,
 // beam or shadow pattern; sky fill and contact darkening are kept.
 let nosun=no_direct_sun();
 let visibility=select(sunlit,0.,nosun);
 let up=sat(n.y);
 let day=g.sun.w;
 let wet=sat(g.climate.x-1.);
 let sky=mix(vec3f(.149,.157,.196),vec3f(.157,.207,.271),day);
 var ambient=sky*(.53+.47*up)+vec3f(.038,.042,.043);
 if part==0. {
    ambient+=transfer;
 }else{
    // Architectural surfaces get warm upward irradiance from the ground,
    // attenuated near the foundation. Skip below the mirrored horizon.
    if g.optics.x>.5 && g.origin.w<.5 && dist<1550. && n.y<.9 {
      let h=bed(p.xz);
      let dh=max(p.y-h,0.);
      let blend=1.-smoothstep(740.,1550.,dist);
      let foot=(1.-smoothstep(.0,5.,dh))*blend;
      ambient*=1.-.32*foot;
      let pigment=mix(vec3f(.028,.152,.162),vec3f(.234,.188,.146),smoothstep(-.8,2.,h));
      // A shaded wall can see illuminated ground. Keep the contribution
      // diffuse and bounded, even if the wall faces away from the sun.
      let fill=mix(sky*.66,sunColor(),sat(visibility)*(.26+.74*sat(dot(n,g.sun.xyz))));
      ambient+=pigment*fill*(.29*blend*(1.-up)/(1.+dh*.026));
    }
 }
 let incidence=select(sat(dot(n,g.sun.xyz)),0.,nosun);
 if architectural_surface(part) {
    let side=(1.-up)*sat(1.-g.climate.x*.39);
    ambient*=mix(vec3f(1.),vec3f(.84,.94,1.06),side*(1.-smoothstep(0.,.42,incidence*visibility)));
 }
 // Warm directional light on facades and roof planes at low elevation.
 let lowSun=(1.-smoothstep(.13,.59,g.sun.y))*(1.-sat(g.climate.x));
 let dusk=twilight();
 let beam=incidence*visibility;
 let diffuse=sunColor()*((1.38+.87*lowSun+.59*dusk)*beam);
 ambient*=late_fill();
 ambient*=1.-dusk*(.51-.42*smoothstep(0.,.37,beam));
 ambient*=1.-.26*(1.-sat(visibility))*(.46+.54*up);
 var lit=albedo*(max(ambient,vec3f(.036))+diffuse);
 if wet>0. && up>.58 && dist<850. {
    let v=normalize(g.origin.xyz+g.eye.xyz-p);
    let sheen=.045+.215*pow(1.-sat(dot(v,n)),4.);
    let water=wet*smoothstep(.58,.97,up)*(1.-smoothstep(180.,850.,dist));
    lit=mix(lit,.80*lit+horizon()*sheen*.56,water);
 }
 return lit;
}

// The planar image is already tonemapped. Its strength must go to zero
// before the atmospheric horizon or it draws a second, dark waterline.
fn water_reflection_visibility(local:vec3f)->f32 {
 let ray=local-g.eye.xyz;
 let elevation=max(0.,g.origin.y+g.eye.y);
 let near_sea=1./(1.+elevation*.002);
 let ext=.000024+near_sea*(.00027*sat(g.climate.x)+.00059*sat(g.climate.x-1.));
 let cap=select(0.,3.912/max(g.atmosphere.x,1.),g.atmosphere.x>0.);
 return exp(-length(ray)*max(ext,cap));
}

// Elevated and inland water uses the same scene as the ocean.
fn water_radiance(p:vec3f,r:vec3f,dist:f32)->vec3f{
 let sky=skyBase(vec3f(r.x,max(.018,r.y),r.z));
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3900. || r.y<=0. {return sky;}
 let hit=scene_ray(p+vec3f(0.,.04,0.),r,dist*.001,dist,true);
 return mix(sky,hit.rgb,hit.weight*(1.-smoothstep(2350.,3900.,dist)));
}
// Terrain xy carries the horizon mask and zw the day and evening
// canopy masks. Suppress the latter before the tiles stream out.
fn grove_occlusion(c:vec4f,p:vec3f)->f32{
    // Both layers are baked solar shadows. Twilight has no direct sun, so
    // no horizon or canopy shadow. Night keeps its previous payload.
    if no_direct_sun() && !at_night() {return 0.;}
    let layers=select(c.yw,c.xz,g.sun.w>.5);
    let dist=length(p-g.origin.xyz-g.eye.xyz);
    let reach=smoothstep(360.,620.,dist)*(1.-smoothstep(2880.,4540.,dist));
    return layers.x+(1.-layers.x)*layers.y*reach;
}
// Foliage instances use one 44-byte record rather than eight 44-byte
// vertices and twelve indices. Atlas tiles 0..35 show elevation; 36..71
// show the very same trees from above, including the asymmetrical stems.
@vertex fn grove_vs(v:MeshIn,@builtin(vertex_index) i:u32)->Surface {
    let root=v.p-g.origin.xyz;
    let eye=g.eye.xyz-root;
    let d2=dot(eye,eye);
    let h=v.n.x;
    let radius=v.n.y;
    let overhead=i>=6u && i<12u;
    let close=i>=12u;
    let reach=select(select(2300.,940.,h<4.),5400.,h>=12.)*(.68+.32*v.c.z);
    let rise=eye.y*eye.y;
    let branch_range=min(282.,h*17.)*(.68+.32*v.c.z);
    // Whole-instance stochastic thinning prevents vertex-by-vertex
    // stretching at altitude or when crossing tile boundaries.
    if d2>reach*reach || (close && d2>branch_range*branch_range) || (overhead && rise<d2*.008) ||
      (!overhead && rise>d2*.972) {
        return Surface(vec4f(0.,0.,-1.,1.),root,v.n,v.c,v.p,2.,vec2f(0.));
    }
    let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),
                               vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
    var uv=corner[i%6u];
    let angle=crown_angle(v.p);
    let right=vec2f(eye.z,-eye.x)*inverseSqrt(max(.0001,dot(eye.xz,eye.xz)));
    var offset=vec3f(right.x*uv.x*radius,h*uv.y,right.y*uv.x*radius);
    var tip=uv.y;
    // Near trees gain two rooted, yawed and inclined lateral bough
    // layers. Trim their trunks so the tree has a single visible base.
    if close {
        let side=select(-1.,1.,i>=18u);
        let turn=right*vec2f(.50,.50)+side*.866*vec2f(-right.y,right.x);
        uv.y=.21+.79*uv.y;
        tip=uv.y;
        let bough=turn*uv.x*radius*.89;
        let lean=right*side*uv.y*radius*.14;
        offset=vec3f(bough.x+lean.x,uv.y*h*.92,bough.y+lean.y);
    }
    if overhead {
        let crown=rotate(vec2f(uv.x,uv.y*2.-1.)*radius,angle);
        tip=select(.625,.49,h<4.);
        offset=vec3f(crown.x,h*tip,crown.y);
    }
    let phase=v.p.x*.049+v.p.z*.082+g.eye.w*(1.47+.54*g.climate.x);
    let wave=sin(g.eye.w*.89+.016*v.p.x-.019*v.p.z);
    let wind=(sin(phase)+.37*wave)*(1.+g.climate.x*.66);
    let flex=wind*min(.28,h*.023)*tip*tip;
    offset+=vec3f(flex,0.,flex*(.23+.11*wave));
    let tile=v.c.x+select(0.,36.,overhead);
    let st=vec2f(uv.x*.5+.5,uv.y);
    // Blend into a filtered 12 x 14 projection as the tree falls
    // below 38 pixels. No extra texture access outside the transition.
    let fov=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
    let pixels=h*g.size.y*.5*fov*inverseSqrt(max(1.,d2));
    let filtered=1.-smoothstep(13.,38.,pixels);
    let shade=select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5);
    let p=root+offset;
    // Interpolate a position in the unit crown, not corner normals that
    // rotate with the camera. All four cards share the same ellipsoid.
    let center=select(.61,.48,h<4.);
    let halfHeight=h*select(.445,.52,h<4.);
    let unit=vec3f(offset.x/radius,(offset.y-center*h)/halfHeight,offset.z/radius);
    return Surface(g.vp*vec4f(p,1.),p,unit,vec4f(st,v.n.z,shade),v.p,tile+filtered*.5,vec2f(radius,halfHeight));
}
@fragment fn tree_fs(s:Surface)->@location(0) vec4f {
    let tile=floor(s.part);
    let filtered=fract(s.part)*2.;
    let full=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+
        s.paint.xy*vec2f(127.,111.)+.5)/1024.;
    let small=(vec2f(1.+tile*14.,1009.)+s.paint.xy*vec2f(12.,14.))/1024.;
    var leaf=textureSampleLevel(grove_atlas,repeat_samp,select(full,small,filtered>=1.),0.);
    if filtered>0. && filtered<1.{
        leaf=mix(leaf,textureSampleLevel(grove_atlas,repeat_samp,small,0.),filtered);
    }
    if leaf.a<.415 {discard;}
    let rgb=leaf.rgb/leaf.a;
    let k=s.paint.z;
    let raw=rgb*rgb;
    let lightness=dot(raw,vec3f(.25,.59,.16));
    let moss=vec3f(.68,.96,.56)*lightness;
    let leafColor=mix(raw,moss,.41)*mix(vec3f(.33,.49,.54),vec3f(.56,.53,.39),k)
        / (1.+2.8*lightness);
    // Reconstruct the visible ellipsoid surface along the viewing ray.
    // Its gradient points outwards in world space at every camera angle.
    let scale=s.occlusion.xyx;
    let toward=g.eye.xyz-s.p;
    let d=length(toward);
    let view=normalize(toward/scale);
    let lateral=s.n-view*dot(s.n,view);
    let point=lateral+view*sqrt(max(.025,1.-dot(lateral,lateral)));
    // Elevation cards carry actual stem height. The overhead card lies
    // flat, so derive height from its reconstructed crown instead.
    let level=select(s.n.y,point.y,tile>=36.);
    let pigment=leafColor*mix(.44,1.,smoothstep(-.94,.09,level));
    let n=normalize(point/scale);
    let pos=s.p+g.origin.xyz+(point-s.n)*scale;
    if at_night(){return tonemap(fog(pigment*vec3f(.014,.036,.078)*(.71+.29*point.y),s.p));}
    let incidence=dot(n,g.sun.xyz);
    let key=sq(sat((incidence+.28)/1.28))*.52+.69*sat(incidence);
    let height=sat(.54+.46*point.y);
    let sky=vec3f(.174,.225,.272)*(.76+.24*sat(n.y))+.051;
    // Twilight: no solar shadow rays or canopy march. The crown takes the
    // uniform umbra (mask 0); sky fill and height darkening remain.
    var mask=0.;
    if !no_direct_sun() {
       mask=(1.-.96*s.paint.w)*sun_visibility(pos)*flight_sun(pos-g.origin.xyz);
       if g.optics.x>.5 {mask*=town_sun(pos,d);}
       else {mask*=district_shadow(pos-g.origin.xyz);}
       if d<620. {mask*=canopy_visibility(pos,d,s.local);}
    }
    let back=sat(dot(-normalize(toward),g.sun.xyz));
    let larch=smoothstep(.69,.92,k)*smoothstep(.41,.76,height);
    let dapple=.76+.46*noise(pos.xz*.69+vec2f(.24*pos.y));
    let warm=mix(pigment,pigment*vec3f(1.42,1.06,.77),larch);
    let rim=(.24+.76*sat(dot(lateral,lateral)))*back*back*height;
    let dusk=twilight();
    let light=key*(1.+.46*(1.-g.sun.w)+.42*dusk)*dapple+sat(-incidence)*.095*(1.-.82*dusk);
    let fill=late_fill()*sky*(1.-dusk*(.55-.34*sat(incidence*mask)));
    let lit=warm*(sunColor()*mask*(light+vec3f(.49,.32,.105)*rim)+fill)*(.73+.41*height);
    return tonemap(fog(lit,s.p));
}
// 64 m horizontal cells, followed by compact oriented volumes. A hit carries
// distance, normal and material. Empty rays retain sky and terrain lighting.
@group(0) @binding(6) var<storage,read> blocks:array<vec4f>;
// Lamps are stored after the box records for every cell in reach.
fn street_lux(p:vec3f,n:vec3f)->vec3f{
 return lamp_irradiance(p,n,false);
}
// For opaque facades, scale the previous 12 m above-lamp cutoff plus the
// height of the actual pole from street grade. Keep the 34 m footprint.
fn lamp_irradiance(p:vec3f,n:vec3f,wall:bool)->vec3f{
 if (!wall && p.y>100.) || any(abs(p.xz)>=vec2f(24576.)){return vec3f(0.);}
 let tile=vec2u((p.xz+24576.)/64.);
 let h=blocks[tile.x+768u*tile.y];
 let first=u32(h.x)+3u*u32(h.y);
 let count=u32(round(fract(h.y)*256.));
 var pool=0.;
 for(var j=0u;j<count;j++){
   let lamp=blocks[first+j];
   let delta=lamp.xyz-p;
   if wall {
      let r2=dot(delta.xz,delta.xz);
      if r2>=1156. {continue;}
      let face=sat(dot(n.xz,delta.xz)*inverseSqrt(max(.01,r2)));
      let pole=lamp.y-lamp.w;
      let reach=4.*(pole+min(12.,sqrt(1156.-r2)));
      let h=sat((p.y-lamp.w)/reach);
      // Strong street bounce, weaker upper-storey spill, no hard band.
      let fade=(1.-h)*(1.-smoothstep(.28,1.,h));
      pool+=face*(1.-smoothstep(225.,1156.,r2))*fade*26./(36.+r2+pole*pole);
      continue;
   }
   let d2=dot(delta,delta);
   let facing=sat(dot(n,delta)*inverseSqrt(max(.01,d2)));
   pool+=facing*(1.-smoothstep(225.,1156.,d2))*smoothstep(-12.,1.,delta.y)*26./(36.+d2);
 }
 return min(pool,.6)*vec3f(1.,.50,.18);
}
// Distance to the actual oriented foundations provides a stable contact
// gradient even in streets completely sheltered from the evening sun.
fn street_contact(p:vec3f,dist:f32)->vec3f{
 if dist>2400. || p.y>126. || any(abs(p.xz)>=vec2f(24576.)){return vec3f(1.,0.,0.);}
 let tile=vec2u((p.xz+24576.)/64.);
 let h=blocks[tile.x+768u*tile.y];
 var visibility=1.;
 var paved=0.;var planted=0.;
 for(var j=0u;j<u32(h.y);j++){
   let index=u32(h.x)+3u*j;
   let b=blocks[index];
   if blocks[index+2u].w<0. {continue;}
   let halfSize=blocks[index+1u];
   let u=vec2f(b.w,halfSize.w);
   let q=p.xz-b.xz;
   let along=vec2f(dot(q,u),dot(q,vec2f(-u.y,u.x)));
   let gap=max(abs(along)-halfSize.xz,vec2f(0.));
   let above=p.y-b.y-halfSize.y;
   let below=b.y-halfSize.y-p.y;
   let weight=(1.-smoothstep(.0,1.2,above))*(1.-smoothstep(1.,4.,below));
   // Soft rectangular lot boundaries share the exact house orientation.
   // Only ground pixels use the paving and planted-bed masks.
   let edge=max(gap.x,gap.y);
   let key=fract(dot(b.xz,vec2f(.1721,.2941)));
   let apron=select(1.22+key*.94,3.85+key*.78,halfSize.y>6. || min(halfSize.x,halfSize.z)>10.);
   let path=(1.-smoothstep(apron-.25,apron+.31,edge))*weight;
   paved=max(paved,path);
   let width=2.46+key*.97;
   let garden=(1.-smoothstep(width-.38,width,edge))*weight;
   planted=max(planted,garden*(.52+.48*key));
   let reach=clamp(halfSize.y*.49,1.65,4.99);
   visibility=min(visibility,1.-.61*weight*sq(1.-sat(length(gap)/reach)));
 }
 return mix(vec3f(visibility,paved,planted),vec3f(1.,0.,0.),smoothstep(1480.,2400.,dist));
}
struct CityHit { d:f32, face:vec3f, color:vec4f }
fn city_ray(p:vec3f,ray:vec3f,limit:f32)->CityHit{
 return city_query(p,ray,limit,false);
}
fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{
 var hit=CityHit(limit,vec3f(0.),vec4f(0.));
 let uv=(p.xz+24576.)/64.;
 var cell=vec2i(floor(uv));
 let step=select(vec2i(-1),vec2i(1),ray.xz>=vec2f(0.));
 let delta=64./max(abs(ray.xz),vec2f(.000001));
 var next=delta*select(fract(uv),1.-fract(uv),step>vec2i(0));
 var start=0.;
 for(var k=0;k<27;k++){
   if any(cell<vec2i(0)) || any(cell>=vec2i(768)) || start>=hit.d { break; }
   let h=blocks[u32(cell.x+cell.y*768)];
   let end=min(hit.d,min(next.x,next.y));
   if h.y>0. && p.y+min(ray.y*start,ray.y*end)<h.z {
     for(var j=0u;j<u32(h.y);j++){
       let index=u32(h.x)+3u*j;
       let b=blocks[index];
       let size=blocks[index+1u];
       let x=vec3f(b.w,0.,size.w);
       let z=vec3f(-size.w,0.,b.w);
       let rel=p-b.xyz;
       let o=vec3f(dot(rel,x),rel.y,dot(rel,z));
       let r=vec3f(dot(ray,x),ray.y,dot(ray,z));
       let ir=select(vec3f(-1.),vec3f(1.),r>=vec3f(0.))/max(abs(r),vec3f(.000001));
       let a=(-size.xyz-o)*ir;
       let c=(size.xyz-o)*ir;
       let lo=min(a,c);
       let hi=max(a,c);
       let near=max(lo.x,max(lo.y,lo.z));
       // Starting in a shell, or hitting a coplanar decorative layer,
       // is not a reflection of a neighbouring building.
       if near>.58 && near<hit.d && near<=min(hi.x,min(hi.y,hi.z)) {
         // Only the outer fade needs the closest occluder. A nearer
         // blocker has the same visibility, independent of material.
         if shadow && near<=.84*limit {return CityHit(near,vec3f(0.),vec4f(0.));}
         var face=select(z,x,near==lo.x);
         if near==lo.y {face=vec3f(0.,1.,0.);}
         hit=CityHit(near,select(face,-face,dot(ray,face)>0.),blocks[index+2u]);
       }
     }
   }
   if next.x<next.y {
     cell.x+=step.x;start=next.x;next.x+=delta.x;
   }else{
     cell.y+=step.y;start=next.y;next.y+=delta.y;
   }
 }
 return hit;
}
fn building_light(o:vec3f,ray:vec3f,hit:CityHit,fp:f32,dist:f32)->vec3f{
 let q=o+ray*hit.d;
 let sun=select(sat(dot(hit.face,g.sun.xyz)),0.,sunset());
 let wall=hit.color.xyz*(vec3f(.135,.167,.215)+.95*sun*sunColor());
 if hit.color.w<0. {return wall;}
 var result=wall;
 if abs(hit.face.y)<.5 {
    let uv=vec2f(dot(q.xz,vec2f(hit.face.z,-hit.face.x)),q.y)/vec2f(3.4,3.65);
    let window=abs(fract(uv)-.5);
    let band=1.-smoothstep(vec2f(.245,.232),vec2f(.351,.37),window);
    if hit.color.w>=1. && hit.color.w<=5. {
       let finish=select(vec3f(.35,.323,.275),vec3f(.293,.124,.073),hit.color.w==3.);
       result=mix(wall,finish*(vec3f(.15,.167,.215)+.95*sun*sunColor()),.64);
    }
    let filtered=mix(band.x*band.y,.35,smoothstep(.48,2.7,fp*(1.+hit.d/max(12.,dist))));
    let glazing=vec3f(.022,.048,.072)+skyBase(reflect(ray,hit.face))*.19;
    result=mix(result,glazing,filtered*select(.51,.91,hit.color.w>0.));
 }else{
    result=mix(wall,vec3f(.21,.236,.247)*(.29+.69*sun),.51);
 }
 let haze=exp(-hit.d*(.00075+.0006*g.climate.x));
 return mix(horizon(),result,haze);
}
fn city_reflection(p:vec3f,n:vec3f,ray:vec3f,fp:f32,background:vec3f)->vec3f{
 let dist=length(p-g.origin.xyz-g.eye.xyz);
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3200. {return background;}
 let o=p+select(-n,n,dot(n,ray)>0.)*.11;
 let hit=scene_ray(o,ray,fp,dist,false);
 return mix(background,hit.rgb,hit.weight*(1.-smoothstep(2350.,3200.,dist)));
}
// Primary reflection rays, in metres. Geometry is queried even outside the
// screen. Aircraft use rigid local-space triangle trees with escape links.
@group(0) @binding(7) var<storage,read> flightTree:array<vec4f>;
@group(0) @binding(9) var ridge_mask:texture_2d<f32>;
struct Bounce { d:f32, rgb:vec3f, weight:f32 }
fn flight_hit(id:u32,o:vec3f,r:vec3f,sun:vec3f,best:Bounce,anyHit:bool)->Bounce{
 var result=best;
 let inv=select(vec3f(-1.),vec3f(1.),r>=vec3f(0.))/max(abs(r),vec3f(1e-8));
 var i=u32(flightTree[id].x);
 if i==0u {return best;}
 let end=u32(flightTree[i].w);
 loop {
    if i>=end {break;}
    let boxA=flightTree[i];
    let boxB=flightTree[i+1u];
    let a=(boxA.xyz-o)*inv;
    let b=(boxB.xyz-o)*inv;
    let lo=min(a,b);
    let hi=max(a,b);
    if max(max(lo.x,lo.y),max(lo.z,.035))>min(min(hi.x,hi.y),min(hi.z,result.d)){
       i=u32(boxA.w);
       continue;
    }
    i+=2u;
    for(var t=0u;t<u32(boxB.w);t++){
       let point=flightTree[i];
       let e1=flightTree[i+1u];
       let e2=flightTree[i+2u];
       i+=3u;
       let h=cross(r,e2.xyz);
       let det=dot(e1.xyz,h);
       if abs(det)<1e-9 {continue;}
       let v=o-point.xyz;
       let u=dot(v,h)/det;
       if u<0. || u>1. {continue;}
       let q=cross(v,e1.xyz);
       let w=dot(r,q)/det;
       if w<0. || w+u>1. {continue;}
       let d=dot(e2.xyz,q)/det;
       if d<=.035 || d>=result.d {continue;}
       if anyHit {return Bounce(d,vec3f(0.),1.);}
       let n=normalize(cross(e1.xyz,e2.xyz))*sign(det);
       let paint=vec3f(point.w,e1.w,e2.w);
       let edge=pow(1.-sat(-dot(r,n)),4.);
       let gloss=pow(sat(dot(reflect(r,n),sun)),76.);
       var color=paint*(vec3f(.19,.245,.31)+sunColor()*sat(dot(n,sun)))+horizon()*(.046+.27*edge)+sunColor()*gloss;
       if id<3u {color+=paint*vec3f(.047,.098,.135)*sat(-n.y)+vec3f(.009,.023,.032);}
       if id==0u{
          let p=o+r*d;
          let radial=max(abs(abs(p.x)-.925),abs(p.y)*2.78);
          if p.z>6.29 && p.z<6.81 && radial<.66 {color+=vec3f(1.,.237,.046)*(2.15*g.power.z);}
       }
       result=Bounce(d,color,1.);
    }
 }
 return result;
}

fn flying(p:vec3f,r:vec3f,hit:Bounce)->Bounce{
 var best=hit;
 let diff=p-g.origin.xyz;
 let near=diff+r*clamp(-dot(diff,r),0.,best.d);
 if dot(near,near)>=128. {return best;}
 let inv=transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz));
 // One traversal call site for all rigid groups, to limit shader expansion.
 for(var id=0u;id<3u;id++){
    var a=inv*diff;var b=inv*r;var l=inv*g.sun.xyz;
    if id==1u || id==2u {
       // Invert the pivot used by articulate() on the main view.
       let angle=-g.tail[id-1u];
       a=vec3f(a.x,rotate(a.yz-g.tail.zw,angle)+g.tail.zw);
       b=vec3f(b.x,rotate(b.yz,angle));
       l=vec3f(l.x,rotate(l.yz,angle));
    }
    best=flight_hit(id,a,b,l,best,false);
 }
 return best;
}

// Traverse the actual elevation field, refine the first crossing and sample
// a terrain normal there. No screen UV, view horizon or fixed mountain card.
fn relief_hit(p:vec3f,r:vec3f,best:Bounce,water:bool)->Bounce{
 if r.y>.78 || (water && r.y<=0.) {return best;}
 var prev=0.;
 var t=6.;
 for(var k=0;k<24;k++){
    let d=min(t,best.d);
    let q=p+d*r;
    if any(abs(q.xz)>vec2f(24574.)) || q.y>4200. {break;}
    let y=bed(q.xz);
    if q.y<max(y,0.) && (!water || y>p.y+.26) {
       var hi=d;
       for(var j=0;j<5;j++){
          let mid=(prev+hi)*.5;
          let a=p+mid*r;
          if a.y<max(0.,bed(a.xz)){hi=mid;}else{prev=mid;}
       }
       if hi>=best.d {break;}
       let h=p+hi*r;
       let level=bed(h.xz);
       let step=vec2f(16.,0.);
       let dx=bed(h.xz+step)-bed(h.xz-step);
       let dz=bed(h.xz+step.yx)-bed(h.xz-step.yx);
       let n=normalize(vec3f(-dx,32.,-dz));
       let rock=smoothstep(.10,.58,1.-n.y);
       let variation=noise(h.xz*.0059)+.46*noise(h.xz*.023);
       let snow=snow_coverage(h.xz,level);
       let albedo=mix(mix(slope_albedo(h.xz,min(970.,level)),vec3f(.173,.162,.161),rock),vec3f(.73,.81,.87),snow);
       // No direct sun in twilight: skip the solar ridge mask as well.
       var sun=select(sat(dot(n,g.sun.xyz)),0.,no_direct_sun());
       if water && period_has(PERIOD_SUNSET_RIDGES) && sun>0. {
          // A lit lake may reflect a slope in the lee of another ridge.
          // Sample at the refined terrain hit, including half-texel centres.
          let dim=vec2f(textureDimensions(ridge_mask));
          let uv=(clamp(h.xz/49152.+.5,vec2f(0.),vec2f(1.))*(dim-1.)+.5)/dim;
          sun*=1.-.97*textureSampleLevel(ridge_mask,repeat_samp,uv,0.).r;
       }
       var shade=albedo*(vec3f(.145,.194,.25)+sunColor()*sun)*(.73+.39*variation);
       if level<.2 {shade=mix(vec3f(.015,.079,.109),horizon(),.29*pow(1.-sat(-r.y),3.));}
       let urban=1.-smoothstep(.71,1.22,length((h.xz-vec2f(2160.,-2430.))/vec2f(1730.,3370.)));
       if level>.2 && level<90. && urban>0. {
          let block=noise(h.xz*.013)+.38*noise(h.xz*.09);
          let paving=mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block));
          shade=mix(shade,paving*(.31+.61*sun),urban);
       }
       let haze=exp(-hi*(.000092+.00024*g.climate.x));
       return Bounce(hi,mix(horizon(),shade,haze),1.-smoothstep(8200.,12600.,hi));
    }
    if t>=best.d {break;}
    prev=t;
    t=1.29*t+8.;
 }
 return best;
}

fn scene_ray(p:vec3f,r:vec3f,fp:f32,dist:f32,water:bool)->Bounce{
 var hit=Bounce(12600.,vec3f(0.),0.);
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 // Clip to the nearest dynamic object before traversing the city and terrain.
 hit=flying(p,r,hit);
 if !water || abs(p.z)<7750. {
    let limit=min(reach,hit.d);
    let b=city_ray(p,r,limit);
    if b.d<limit {
       hit=Bounce(b.d,building_light(p,r,b,fp,dist),1.-smoothstep(.80*reach,reach,b.d));
    }
 }
 hit=relief_hit(p,r,hit,water);
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return hit;
}
// Trace parallel rays once over the aircraft footprint, independent of
// camera resolution and number of receivers. Store nearest solar distance
// in the otherwise unused depth attachment; no raster caster in RT mode.
@fragment fn solar_depth(q:Quad)->@builtin(frag_depth) f32 {
 let sun=g.sun.xyz;
 let right=normalize(cross(vec3f(0.,1.,0.),sun));
 let up=cross(sun,right);
 let inv=transpose(mat3x3f(g.body[0].xyz,g.body[1].xyz,g.body[2].xyz));
 let o=inv*(sun*32.+12.*(right*q.uv.x+up*q.uv.y));
 let r=inv*(-sun);
 var best=Bounce(2250.,vec3f(0.),0.);
 let groupCount=select(select(3u,9u,g.controls.w>.01),1u,g.flap.w>.5);
 for(var k=0u;k<groupCount;k++){
    let id=select(k,k+5u,k>=3u);
    var a=o;var b=r;
    if id>=8u {
       // Invert the mesh transforms of the three retractable struts
       // and wheels, preserving the ray parameter for nonuniform stretch.
       let i=(id-8u)/2u;
       let side=select(select(1.,-1.,i==1u),0.,i==0u);
       let pivot=vec3f(side*1.7,-.27,select(1.02,-5.13,i==0u));
       let fold=1.-smoothstep(.015,.985,g.controls.w);
       let stroke=g.gear[i]+.213*fold*fold-select(.0,.10,i==0u);
       let len=select(1.33,1.43,i==0u);
       a-=pivot+vec3f(0.,select(.087,.204,i==0u)*fold,0.);
       if i==0u {
          a=vec3f(a.x,rotate(a.yz,-1.74*fold));
          b=vec3f(b.x,rotate(b.yz,-1.74*fold));
       }else{
          a=vec3f(rotate(a.xy,side*1.89*fold),a.z);
          b=vec3f(rotate(b.xy,side*1.89*fold),b.z);
       }
       if id%2u==1u{
          let spin=g.gear.w/select(.4,.3,i==0u);
          a=vec3f(a.x,rotate(a.yz+vec2f(len-stroke,0.),spin)-vec2f(len,0.));
          b=vec3f(b.x,rotate(b.yz,spin));
       }else{
          a.y/=1.-stroke/len;b.y/=1.-stroke/len;
       }
       a+=pivot;
    }else if id>0u {
       let tilt=-g.tail[id-1u];
       a=vec3f(a.x,rotate(a.yz-g.tail.zw,tilt)+g.tail.zw);
       b=vec3f(b.x,rotate(b.yz,tilt));
    }
    best=flight_hit(id,a,b,b,best,false);
 }
 return sat((best.d-.01)/2249.99);
}
// A local receiver needs a small slope-dependent offset and a single
// bilinear comparison. Only distant receivers need the expanding solar disc.
fn fuselage_sun(p:vec3f,n:vec3f,nl:f32)->f32{
 if no_direct_sun(){return 1.;}
 let pitch=24./f32(textureDimensions(shadow_tex).x);
 let v=g.light*vec4f(p+n*pitch*(1.14-.55*nl),1.);
 let uv=.5+v.xy*vec2f(.5,-.5);
 let bias=(.061+pitch*.68/max(.099,nl))/2249.99;
 let lit=textureSampleCompareLevel(shadow_tex,shadow_sampler,uv,v.z-bias);
 return smoothstep(.08,.92,lit);
}
fn flight_sun(local:vec3f)->f32{
 if g.canopy_origin.z>.5 || no_direct_sun(){return 1.;}
 let sun=g.sun.xyz;
 let depth=-dot(local,sun);
 let radial=local+depth*sun;
 if depth< -12. || depth>2200. || dot(radial,radial)>sq(12.+depth*.00465) {return 1.;}
 let v=g.light*vec4f(local,1.);
 let uv=v.xy*vec2f(.5,-.5)+.5;
 let radius=clamp(depth*.00465/24.,.00093,.135);
 let z=v.z-.000037;
 var blocked=0.;
 if g.optics.x<0. {
    if any(abs(uv-.5)>=vec2f(.499)){return 1.;}
    return mix(textureSampleCompareLevel(shadow_tex,shadow_sampler,uv,z),1.,smoothstep(300.,640.,depth));
 }
 let count=select(5u,9u,depth>65.);
 for(var i=0u;i<count;i++){
    let disc=array<vec2f,9>(vec2f(0.),vec2f(.66,.22),vec2f(-.66,-.22),vec2f(-.22,.66),vec2f(.22,-.66),
          vec2f(.44,.77),vec2f(-.44,-.77),vec2f(-.77,.44),vec2f(.77,-.44));
    let tap=uv+disc[i]*radius;
    if all(abs(tap-.5)<vec2f(.499)){
       blocked+=1.-textureSampleCompareLevel(shadow_tex,shadow_sampler,tap,z);
    }
 }
 return 1.-blocked/f32(count)*(1.-smoothstep(640.,2200.,depth));
}

// Stable, bounded visibility queries for architecture. Cell headers contain
// a conservative upper bound over the sunward corridor, including empty cells.
fn town_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 // All callers use scene rays. Economy and preview use district_shadow directly.
 if dist>3250. || any(abs(p.xz)>=vec2f(24576.)){return 1.;}
 let cell=vec2u((p.xz+24576.)/64.);
 let packed=u32(blocks[cell.x+768u*cell.y].w);
 if p.y>=f32(packed)-8. {return 1.;}
 let limit=1150.;
 let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);
 return 1.-.94*(1.-smoothstep(.84*limit,limit,blocker.d))*(1.-smoothstep(2250.,3250.,dist));
}

// Sky-facing visibility for water, where the terrain vertex mask is not
// available. The longer dusk ray reaches across the valley to the next ridge.
fn ridge_eclipse(p:vec3f)->f32{
 if g.optics.x<0. || no_direct_sun(){return 0.;}
 let cell=vec2i(floor((p.xz+vec2f(2048.,7168.))/64.));
 if all(cell>=vec2i(0)) && all(cell<vec2i(128)){
    let h=blocks[arrayLength(&blocks)-16384u+u32(cell.x+128*cell.y)];
    if p.y>=select(h.y,h.x,g.sun.w>.5){return 0.;}
 }
 var t=16.; var eclipse=0.;
 for(var k=0;k<20;k++){
    let q=p+g.sun.xyz*t;
    if q.y>4150. || any(abs(q.xz)>vec2f(24574.)){break;}
    let d=bed(q.xz)-q.y;
    let width=1.6+.013*t;
    eclipse=max(eclipse,smoothstep(-width,width,d-1.55));
    if eclipse>=1. {break;}
    t=t*1.37+6.;
 }
 return eclipse;
}

@group(0) @binding(8) var<storage,read> crowns:array<vec4f>;
fn crown_angle(root:vec3f)->f32{
 return 6.2831853*fract(dot(root.xz,vec2f(.12371,.39453)));
}
fn crown_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 return canopy_visibility(p,dist,vec3f(1e6));
}
fn canopy_visibility(p:vec3f,dist:f32,owner:vec3f)->f32{
 if no_direct_sun() || g.optics.x<0. {return 1.;}
 if dist>=620. || p.y>1450. || g.origin.w>.5 {return 1.;}
 let sun=g.sun.xyz;
 let right=normalize(cross(sun,vec3f(0.,1.,0.)));
 let up=cross(right,sun);
 let bin=vec2i(floor((vec2f(dot(right,p),dot(up,p))-g.canopy_origin.xy)/12.+64.));
 if any(bin<vec2i(0)) || any(bin>=vec2i(128)){return 1.;}
 let header=crowns[bin.x+128*bin.y];
 var trans=1.;
 for(var i=0u;i<u32(header.y);i++){
    let stem=crowns[u32(header.x)+i];
    // A crown receives shadows from neighbours, never from its own card.
    if all(abs(stem.xyz-owner)<vec3f(.01)){continue;}
    let data=u32(stem.w);
    let h=f32(data&511u)/14.;
    let r=f32((data>>9u)&511u)/16.;
    let d=p-stem.xyz;
    let x=dot(d,right);
    if abs(x)>r {continue;}
    let t=-dot(d.xz,sun.xz)/dot(sun.xz,sun.xz);
    let y=d.y+t*sun.y;
    var opacity=0.;
    if t>.04 && y>0. && y<h {
       let uv=vec2f(.5+.5*x/r,y/h);
       let tile=f32(data>>18u);
       let coord=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+uv*vec2f(127.,111.)+.5)/1024.;
       opacity=textureSampleLevel(grove_atlas,repeat_samp,coord,0.).a;
    }
    let plan=(h*select(.625,.49,h<4.)-d.y)/sun.y;
    let radial=length(d.xz+plan*sun.xz)/max(.01,r);
    if plan>0. && radial<1. {
       let tile=36.+f32(data>>18u);
       let uv=.5+.5*rotate((d.xz+plan*sun.xz)/r,-crown_angle(stem.xyz));
       let coord=(vec2f(tile%8.,floor(tile/8.))*vec2f(128.,112.)+uv*vec2f(127.,111.)+.5)/1024.;
       opacity=max(opacity,.91*textureSampleLevel(grove_atlas,repeat_samp,coord,0.).a);
    }
    trans*=1.-.86*opacity;
    if trans<.09 {break;}
 }
 return mix(trans,1.,smoothstep(360.,620.,dist));
}

// Groups 6 and 7 hold static world triangles. Each triangle keeps its
// actual silhouette, including thin reef branches and open hangar doors.
fn detail_sun(p:vec3f,dist:f32)->f32{
 if no_direct_sun(){return 1.;}
 if g.optics.x<.5 || dist>1650. || g.origin.w>.5 {return 1.;}
 let field=all(abs(p.xz-g.pavement[0].xy)<vec2f(850.,2580.));
 let inland=p.x>3500. && p.x<10200. && p.z< -500. && p.z> -8600.;
 if !field && !inland {
    if p.y>12. || p.y< -9. {return 1.;}
    // Each rocky transect has a limited horizontal extent. Include the
    // full reach of the low sun and the lodges at the waterline.
    let q=p.xz;
    if !(all(abs(q-vec2f(3770.,21620.))<vec2f(320.,425.)) ||
         all(abs(q-vec2f(1685.,11210.))<vec2f(480.,250.)) ||
         all(abs(q-vec2f(3050.,9196.))<vec2f(480.,270.)) ||
         all(abs(q-vec2f(-2165.,-4003.))<vec2f(520.,300.)) ||
         all(abs(q-vec2f(2175.,-8190.))<vec2f(490.,490.))) {return 1.;}
 }
 let id=select(6u,7u,field);
 let sun=g.sun.xyz;
 let hit=flight_hit(id,p+sun*.017,sun,sun,Bounce(select(190.,495.,field),vec3f(0.),0.),true);
 return 1.-.97*hit.weight*(1.-smoothstep(1180.,1650.,dist));
}
// Boxes in the survey share their eight corners. Reconstruct per-face normals
// only for this unit-vector marker. Ordinary terrain keeps its smooth normals.
fn district_normal(raw:vec3f,p:vec3f,relative:bool)->vec3f{
 let f=cross(dpdy(p),dpdx(p));
 if all(abs(raw-vec3f(.6,-.8,0.))<vec3f(.0001)){
    let normal=f*inverseSqrt(max(1e-18,dot(f,f)));
    return select(-normal,normal,dot(normal,select(g.eye.xyz+g.origin.xyz-p,-p,relative))>=0.);
 }
 return normalize(raw);
}
// One world-space meadow pattern crosses former parcel boundaries.
// Road, sidewalk, and other hardscape meshes remain above the turf.
fn park_turf(p:vec2f)->vec3f{
 let grove=noise(p*.029+noise(p*.012)*1.7);
 let lawn=noise(p*.13)*.54+noise(p*.69)*.31+.15*noise(p*2.7);
 let leaf=mix(vec3f(.031,.071,.021),vec3f(.148,.183,.055),smoothstep(.23,.81,grove));
 return leaf*(.66+.68*lawn);
}
fn neighbourhood(c:vec3f,p:vec3f,fp:f32,n:vec3f)->vec3f{
 // Fade the verge into the hills. No fictitious grid under the actual roads.
 if p.x<530.||p.x>4100.||p.z< -5440.||p.z>6770.{return c;}
 let edge=abs((p.xz-vec2f(2170.,-2410.))/vec2f(1560.,2660.));
 let city=(1.-smoothstep(.76,1.08,length(edge)))*smoothstep(7.,17.,p.y)*(1.-smoothstep(42.,78.,p.y));
 let turf=noise(p.xz*.053+noise(p.xz*.011));
 let dry=noise(rotate(p.xz,.73)*vec2f(.11,.29));
 let verge=mix(vec3f(.032,.071,.026),vec3f(.25,.227,.104),smoothstep(.26,.83,.67*turf+.33*dry));
 let park=(p.xz-vec2f(2390.,-3220.))/vec2f(205.,145.);
 let turfBlend=1.-smoothstep(.99,1.19,length(park));
 let ground=mix(c,verge,city*.61);
 if turfBlend>0. {return mix(ground,park_turf(p.xz),turfBlend);}
 return ground;
}
fn curb_line(distance:f32,half_width:f32,pixel:f32)->f32{
 let radius=max(.012,pixel*.5);
 return (1.-smoothstep(half_width-radius,half_width+radius,abs(distance)))*sat(half_width/radius);
}
fn district_road(tag:f32,a:vec3f,p:vec3f,fp:f32)->vec3f{
 let grain=mix(noise(p.xz*.43),.5,smoothstep(.6,2.,fp));
 let asphalt_patch=noise(p.xz*.017);
 let near=1.-smoothstep(.4,1.8,fp);
 let st=a.xy;
 if tag==27.{
    // Four footways, keyed to the original street's actual design width.
    let flagstone=a.z>8.;
    let promenade=a.z>4.;
    let brick=a.z<2.6;
    let spacing=select(select(vec2f(.88,1.37),vec2f(1.72,2.31),brick),select(vec2f(.65,1.1),vec2f(.51,.88),flagstone),promenade);
    var tile=st*spacing;
    tile.x+=.5*fract(floor(tile.y)*.5);
    let seam=abs(fract(tile)-.5);
    let grout=.31*curb_line(min(seam.x,seam.y),.027,fp);
    let rim=curb_line(abs(st.y)-a.z*.5-.13,.13,fp);
    if abs(a.z-8.5)<.01 {
       let border=curb_line(abs(st.y)-3.55,.25,fp);
       let band=curb_line(abs(st.y)-3.05,.07,fp);
       let joint=curb_line(fract(st.x/11.)-.5,.011,fp/11.);
       let stone=mix(vec3f(.441,.453,.435),vec3f(.139,.158,.173),border);
       return mix(stone,vec3f(.58,.341,.175),band)*(.91+.16*grain+.09*asphalt_patch-near*(grout+.23*joint));
    }
    let paving=select(select(vec3f(.446,.423,.361),vec3f(.36,.235,.172),brick),select(vec3f(.425,.43,.414),vec3f(.506,.437,.326),flagstone),promenade);
    let guide=curb_line(abs(st.y)-a.z*.5+.52,.126,fp);
    let c=paving*(.87+.18*grain+.12*asphalt_patch+near*(.16*rim-grout));
    return mix(c,vec3f(.733,.528,.222),guide*near*select(.19,.79,promenade));
 }
 let half_road=max(1.,a.z*.5)-.57;
 let minor=tag==26.;
 let avenue=a.z>14.5;
 let lane=select(half_road,half_road*.5,avenue);
 let lateral=abs(st.y);
 let wheel=abs(fract(lateral/lane)-.5)*lane;
 let worn=curb_line(wheel-min(.764,.241*lane),.26,fp);
 let slope=1.-.168*smoothstep(half_road-.47,half_road+.4,lateral);
 // Six carriageway sections and two types of marked crossings. The UVs
 // follow each survey curve and survive the clipping at intersections.
 let quay=avenue&&a.z<19.4;
 let narrow=a.z<12.3;
 let bus=a.z>13.2&&!avenue;
 var color=select(vec3f(.122,.138,.152),vec3f(.173,.175,.171),minor);
 if quay{color=vec3f(.132,.142,.145);}
 if narrow&&!minor{color=vec3f(.152,.144,.126);}
 if minor{
   let cobble=fract(st*vec2f(1.87,2.45));
   color*=1.-near*.29*curb_line(min(cobble.x,cobble.y),.057,fp*2.);
 }
 let gutter=curb_line(lateral-half_road+.21,.18,fp);
 let drain=curb_line(fract(st.x/27.)-.5,.021,fp/27.);
 color*=1.-gutter*(.12+.45*drain);
 if bus||quay {
    let bike=1.-smoothstep(1.35,1.6,half_road-lateral);
    color=mix(color,select(vec3f(.327,.096,.069),vec3f(.085,.239,.174),quay),.66*bike);
 }
 let repair=1.-smoothstep(.91,1.01,abs(fract(st.x*.028+.009*grain)-.5)*2.);
 color*=1.-.115*near*repair*step(.69,asphalt_patch);
 let tar=noise(st*vec2f(.041,.76)+.26*asphalt_patch);
 let resurfaced=noise(floor(st*vec2f(.054,.34))+.047);
 color*=slope*(.73+.31*asphalt_patch+.18*grain-.18*worn
              +near*(.16*(tar-.5)+.19*(resurfaced-.5)));
 color*=.83+.17*smoothstep(.0,1.35,half_road-lateral);
 if !minor{
   var center=curb_line(lateral-select(0.,.187,tag==24.),.095,fp);
   var stripe=curb_line(lateral-half_road,.113,fp);
   if avenue{stripe+=curb_line(lateral-lane,.096,fp)*curb_line(fract(st.x/8.4)-.5,.226,fp/8.4);}
   if tag==28.{
     center=0.;
     if avenue{color=mix(color,vec3f(.31,.145,.088),.38);}
     stripe=curb_line(fract(st.y/1.188)-.5,.245,fp/1.188)*curb_line(lateral,half_road-.22,fp);
   }
   if narrow{center*=curb_line(fract(st.x/6.)-.5,.23,fp/6.);}
   if quay||bus{stripe+=curb_line(lateral-half_road+1.5,.086,fp);}
   let fresh=.72+.16*grain;
   color=mix(color,vec3f(.94,.94,.86),sat(stripe*fresh));
   color=mix(color,vec3f(.98,.66,.14),center*fresh);

 }
 return color;
}
// Atmospheric sky stays visible in shade. Only the solar disc and its
// narrow halo depend on an unblocked ray from the pane towards the sun.
fn window_sky(dir:vec3f,exposure:f32)->vec3f{
 let a=sat(dot(dir,g.sun.xyz));
 let disc=.454*pow(a,23.)+.81*pow(a,162.)+1.02*pow(a,920.);
 return max(vec3f(0.),skyBase(dir)-sunColor()*disc*(1.-sat(exposure)));
}
fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32)->vec3f{
 let k=round(a.w);
 var c=a.xyz;
 if k==50. {
   return park_turf(p.xz);
 }
 if k==66. || k==65. {
    let uv=rotate(p.xz,.13)*.24;
    let gap=abs(fract(uv)-.5);
    let joint=curb_line(min(gap.x,gap.y),.009,fp*.24);
    return c*(.93+.09*noise(floor(uv))+.05*noise(p.xz*1.35)-.23*joint*(1.-smoothstep(.15,1.6,fp)));
 }
 if k==67. {
    var uv=rotate(p.xz,.06)*vec2f(1.14,2.6);
    uv.x+=.5*(floor(uv.y)%2.);
    let gap=abs(fract(uv+.5)-.5);
    return c*(.83+.27*noise(floor(uv))-.28*curb_line(min(gap.x,gap.y),.042,fp)*(1.-smoothstep(.1,.65,fp)));
 }
 if k==48. {
   let grain=mix(noise(p.xz*13.),.5,smoothstep(.026,.15,fp));
   return c*(.79+.24*noise(p.xz*.36)+.19*grain);
 }
 if k==46. {
   let uv=rotate(p.xz,.25)*vec2f(.74,1.57);
   let joint=abs(fract(uv)-.5);
   let grain=noise(p.xz*1.46);
   let seam=curb_line(min(joint.x,joint.y),.036,fp);
   let pavingPatch=noise(floor(uv)*.28);
   return c*(.84+.28*pavingPatch+.19*(grain-.5)-.28*seam*(1.-smoothstep(.25,1.,fp)));
 }
 if k>=24.&&k<=28.{return district_road(k,c,p,fp);}
 if k==31.{
   // Sheltered river: ripples driven by two incommensurate streams, no
   // open-ocean swells or foam. Desaturate the shaded channel at depth.
   let a0=noise(p.xz*.092+vec2f(g.eye.w*.094,-g.eye.w*.15));
   let a1=noise(rotate(p.xz,.63)*.413-vec2f(g.eye.w*.28,0.));
   let ripple=normalize(vec3f((a0-.5)*.285,1.,(a1-.5)*.153));
   let ray=normalize(p-g.origin.xyz-g.eye.xyz);
   let reflected=water_radiance(p,reflect(ray,ripple),length(p-g.origin.xyz-g.eye.xyz));
   let fresnel=.041+.122*pow(1.-sat(dot(-ray,ripple)),3.);
   let wall=smoothstep(.76,1.,abs(a.y));
   let river=select(vec3f(.014,.077,.071),vec3f(.031,.017,.039),period_has(PERIOD_LIT_WATER));
   return (river*(.72+.43*a0+.19*a1)*mix(.23,1.,light)+reflected*(fresnel+select(0.,.107,period_has(PERIOD_LIT_WATER)))*select(select(1.,water_light(light),period_has(PERIOD_LIT_WATER)),1.,no_direct_sun()))*(1.-.46*wall);
 }
 let near=1.-smoothstep(.35,1.8,fp);
 if k>=1.&&k<=5.&&abs(n.y)<.58{
   let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
   let u=dot(p.xz,tangent);
   let pitch=select(vec2f(2.45,3.63),vec2f(4.25,3.19),k==3.);
   let floor_bands=curb_line(fract(p.y/14.3+.028)-.5,.058,fp/14.3);
   let ribs=curb_line(fract(u/(pitch.x*2.))-.5,.071,fp/(pitch.x*2.));
   let cells=vec2f(u,p.y)/pitch;
   let panes=abs(fract(cells)-.5);
   var w=vec2f(.355,.313);
   if k==2.{w=vec2f(.332,.31);}
   if k==3.{w=vec2f(.211,.246);}
   if k==4.{w=vec2f(.286,.32);}
   if k==5.{w=vec2f(.401,.362);}
   let masonry=select(vec3f(.35,.338,.30),vec3f(.36,.179,.111),k==3.);
   c=mix(c,masonry,select(.59,.31,k==5.));
   let aa=clamp(vec2f(.55*fp)/pitch,vec2f(.005),vec2f(.45));
   let band=1.-smoothstep(w-aa,w+aa,panes);
   let fade=smoothstep(.75,3.8,fp);
   let mask=mix(band.x*band.y,w.x*w.y*4.,fade);
   let dir=reflect(normalize(p-g.origin.xyz-g.eye.xyz),n);
   let exposure=select(sat(dot(n,g.sun.xyz))*light,0.,no_direct_sun());
   let sky=window_sky(dir,exposure);
   let room=mix(noise(floor(cells)),.5,fade);
   let room_cluster=noise(floor(cells*vec2f(.25,.5))+vec2f(k,12.));
   let level=noise(vec2f(floor(cells.y),k*7.14));
   let lamps=smoothstep(.589,.78,.68*room+.23*room_cluster+.21*level);
   let lit=(1.-g.sun.w)*mix(lamps,.166,fade);
   let shade=mix(vec3f(1.,.436,.153),vec3f(.7,.844,1.),smoothstep(.39,.87,room_cluster+.11*level));
   let horizonFade=smoothstep(17.,102.,p.y);
   let view=normalize(p-g.origin.xyz-g.eye.xyz);
   let grazing=pow(1.-sat(abs(dot(n,view))),3.);
   let coating=mix(vec3f(.025,.082,.113),vec3f(.052,.068,.072),.26+.46*level);
   var glass=(coating+c*.083)*(.48+.77*exposure)+sky*(.101+.113*room+.24*grazing+.058*horizonFade)+shade*lit*1.41;
   if a.w-k>.3125 {
      // Low-glare tower at distances where the Blender veneer is culled.
      glass=(coating+c*.083)*(.52+.53*exposure)+sky*.072+shade*lit*1.41;
   }else if g.optics.x>.5 && mask>.025 && k!=3. {
      let film=facade_glass(p,n,coating,light,fp,false);
      glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
   }
   let sill=curb_line(panes.y-w.y,.025,fp/pitch.y);
   let mullion=curb_line(panes.x,.012,fp/pitch.x);
   let frame=select(vec3f(.203,.217,.231),vec3f(.424,.399,.342),k==4.);
   // A window reflects incoming radiance, even on the shaded side.
   let d=length(p-g.origin.xyz-g.eye.xyz);
   let wall=land_radiance(c,p,n,d,light,3.5,vec3f(0.));
   let frameLit=land_radiance(frame,p,n,d,light,3.5,vec3f(0.));
   let surface=mix(wall,glass,mask*(1.-.26*mullion))*(1.-.22*sill);
   let frontage=mix(surface,frameLit,ribs*select(.44,.19,k==3.))*(1.-.27*floor_bands);
   let lobby=(1.-smoothstep(25.,38.,p.y))*mask*near*noise(floor(cells)+.91);
   return frontage*(.88+.12*smoothstep(23.,85.,p.y))+vec3f(.355,.195,.068)*lobby*(1.-g.sun.w);
 }else if k==6.||k==12.||k==11.||k==7.||k==19.{
   let grain=noise(p.xz*.43);
   let scale=select(vec2f(.72,1.35),vec2f(2.82,3.21),k==12.);
   let gap=abs(fract(p.xz*scale)-.5);
   c*=.86+.19*grain-.25*near*curb_line(min(gap.x,gap.y),.038,fp);
   if k==6.&&n.y>.85{
     // Rolled membrane, patched slabs, ballast, service aisles.
     let panels=abs(fract((p.xz+vec2f(p.y,0.))/vec2f(3.77,7.55))-.5);
     let joint=curb_line(min(panels.x,panels.y),.052,fp*.23);
     let repair=noise(floor((p.xz+vec2f(p.y,0.))/vec2f(3.77,7.55))+.13);
     let stain=smoothstep(.54,.86,noise(p.xz*.23)*.54+noise(p.xz*.064)*.46);
     c*=.67+.26*noise(p.xz*.069)+.17*grain-.29*joint+.28*(repair-.5)-.27*stain;
     c=mix(c,c.bgr*vec3f(1.26,1.09,.81),.53*noise(vec2f(floor(p.y*.51),.2)));
   }
   if k==19.{
     let uv=abs(fract(p.xz/vec2f(2.96,12.8))-.5);
     c+=vec3f(.63)*curb_line(uv.x,.028,fp/3.)*smoothstep(.15,.21,uv.y);
   }
   if k==11.{c+=vec3f(.021,.052,.085);}
 }else if k==23.{
   c=mix(c,vec3f(.039,.091,.137),.61*(1.-curb_line(fract((p.x+p.z)*.54)-.5,.063,fp*.54)));
 }else if k==13.||k==20.||k==21.{
   c=select(c,vec3f(1.,.22,.07),k!=13.)*(1.+2.7*(1.-g.sun.w));
 }else if k==14.||k==18.||k==22.{
   if k==14.&&n.y>.8{
      let louver=abs(fract(p.xz*.237)-.5);
      c*=.76+.21*noise(p.xz*.128)-.43*curb_line(length(louver)-.24,.097,fp*.237);
   }else{
      c*=1.-.19*near*curb_line(fract(p.y*2.7)-.5,.11,fp*2.7);
   }
 }else if k==30.||k==9.||k==16.{
   let leaf=noise(p.xz*.44+p.y*.24);
   let sprig=noise(p.xz*.96-p.y*.31);
   let cluster=noise(p.xz*.061);
   c*=.53+.63*leaf+.28*sprig*near;
   if k==30. {
     c*=mix(vec3f(.61,.72,.79),vec3f(1.25,1.,.72),cluster);
     c*=.64+.36*sat(n.y+.18);
   }
 }else if k==29.{
   c=mix(c,vec3f(.015,.046,.069),smoothstep(.06,.49,abs(n.y))*(1.-smoothstep(.74,.99,abs(n.y))));
 }else{
   let mortar=curb_line(fract(p.y*.193)-.5,.036,fp*.193);
   c*=.85+.16*noise(p.xz*.23)-.21*mortar*(1.-abs(n.y));
 }
 return c;
}

// Single-plane reflections use the unperturbed face normal. Sample the local
// survey along the reflected azimuth to retain the actual mountain skyline.
fn facade_glass(p:vec3f,n:vec3f,tint:vec3f,light:f32,fp:f32,framed:bool)->vec3f{
 let eyeRay=normalize(p-g.origin.xyz-g.eye.xyz);
 let ray=reflect(eyeRay,n);
 // Twilight: reflections stay, the sunlit-pane and gloss terms go to zero.
 let nosun=no_direct_sun();
 let exposure=select(light*sat(dot(n,g.sun.xyz)),0.,nosun);
 var environment=window_sky(ray,exposure);
 if g.optics.x>.5 && ray.y>.025 {
    let cloud=mass(wind_coord(p+ray*max(1.,(2450.-p.y)/ray.y)));
    environment=mix(environment,vec3f(.69,.74,.79)*(.44+.56*g.sun.w),.64*smoothstep(.43,.68,cloud+.035*g.climate.x));
 }
 let blend=smoothstep(-.04,.06,ray.y);
 if g.optics.x>=0. && (g.optics.x<.5 || g.origin.w>.5) {
    var ridge=-2.;
    for(var i=0;i<3;i++){
       let d=vec3f(420.,2250.,6380.)[i];
       ridge=max(ridge,(max(bed(p.xz+normalize(ray.xz+vec2f(.00001))*d),0.)-p.y)/d);
    }
    let slope=ray.y/max(length(ray.xz),.001);
    environment=mix(vec3f(.073,.112,.12),environment,smoothstep(ridge-.017,ridge+.017,slope));
 }else if ray.y<0. {
    environment=mix(vec3f(.042,.097,.105),environment,blend);
 }
 let env=city_reflection(p,n,ray,fp,environment);
 let fresnel=.055+.945*pow(1.-sat(abs(dot(eyeRay,n))),5.);
 let gloss=select(pow(sat(dot(ray,g.sun.xyz)),1650./(1.+min(fp,3.)*2.)),0.,nosun);
 let back=tint*(.28+.23*g.sun.w)+vec3f(.009,.016,.021);
 // Recessed smoke and bronze sashes reveal a dark interior head-on.
 let clear=1.-smoothstep(.049,.084,tint.r);
 let faceWeight=select(.15+.18*clear,.25+.39*clear,g.optics.x>.5);
 let glass=mix(back*(.5+.71*exposure),env*(1.-twilight()*(.43-.52*smoothstep(0.,.46,exposure))),mix(faceWeight,.965,fresnel))+sunColor()*gloss*light*smoothstep(0.,.07,dot(n,g.sun.xyz))*(.69+1.6*fresnel)*blend;
 if framed {
    // The mullions, sills and service grilles already occupy their true
    // elevations. Keep the reflection continuous across adjacent panes.
    let occupied=smoothstep(.103,.131,tint.r)*sq(1.-g.sun.w);
    return glass+vec3f(.63,.34,.14)*occupied*(1.-fresnel);
 }
 let cells=vec2f(select(p.x,p.z,abs(n.x)>abs(n.z)),p.y)/vec2f(2.55,3.35);
 let joint=abs(fract(cells)-.5);
 let mullion=max(curb_line(joint.x,.009,fp/2.55),curb_line(joint.y,.009,fp/3.35));
 return mix(glass,vec3f(.024,.036,.051),.67*mullion*(1.-smoothstep(.15,.56,fp)));
}

// World-locked stone courses, brick bond, board-formed concrete and slate.
// Project onto the dominant wall axis to avoid amplifying normal quantization
// into long streaks. Mortar and louvres fade before they become subpixel.
fn wall_finish(k:f32,colour:vec3f,p:vec3f,n:vec3f,fp:f32)->vec3f {
 let horizontal=select(p.x,p.z,abs(n.x)>abs(n.z));
 let q=select(vec2f(horizontal,p.y),p.xz,abs(n.y)>.71);
 // Choose the dominant projected axis on oblique faces. A varying normal
 // multiplied by a kilometre-scale world position would make the seams swim.
 if k==43. || k==44. {
    let wood=select(q,q.yx,k==44.);
    let spacing=select(.169,.208,k==44.);
    let row=wood.x/spacing;
    let offset=abs(fract(row)-.5);
    let fade=1.-smoothstep(.17,.87,fp/spacing);
    let gap=smoothstep(.405,.495,offset);
    let bevel=1.-smoothstep(.013,.061,abs(offset-.376));
    let fibre=noise(wood*vec2f(45.,1.73))-.5;
    let board=noise(vec2f(floor(row)*7.1,wood.y*.2))-.5;
    let wear=noise(wood*vec2f(.94,.27))-.5;
    return colour*(1.+.094*wear+fade*(.15*board-.36*gap+.124*bevel+.13*fibre));
 }
 if k==45. {
    let lateral=select(horizontal,select(p.x,p.z,abs(n.x)>.001),abs(n.y)>.999);
    let rib=abs(fract(lateral/.515)-.5);
    let fold=(1.-smoothstep(.01,.054,rib));
    let gleam=1.-smoothstep(.01,.044,abs(rib-.057));
    let wash=noise(p.xz*.13);
    let age=noise(vec2f(floor(p.y*.27),.32));
    let patina=mix(colour,vec3f(.135,.147,.143),.24+.38*age);
    return patina*(.79+.21*wash+.14*noise(p.xz*.4)+(.28*gleam-.52*fold)*(1.-smoothstep(.04,.275,fp)));
 }
 if k==42.{
    let fins=cos(q.y*29.4)*(1.-smoothstep(.04,.21,fp));
    return colour*(.78+.46*fins);
 }
 var span=vec2f(1.44,.68);
 if k==39.{span=vec2f(2.7,1.65);}
 if k==40.{span=vec2f(.356,.132);}
 if k==41.{span=vec2f(.84,1.21);}
 let y=q.y/span.y;
 let stagger=select(0.,.5*fract(floor(y)*.5)*2.,k==38.||k==40.);
 let cell=vec2f(q.x/span.x+stagger,y);
 let local=abs(fract(cell)-.5);
 let seam=min((.5-local.x)*span.x,(.5-local.y)*span.y);
 let clarity=1.-smoothstep(.23,.98,fp/span.y);
 let joint=curb_line(seam,select(.019,.008,k==40.),fp)*clarity;
 let vein=noise(floor(cell)+.23);
 let lime=select(-.39,.44,k==40.);
 let wear=noise(vec2f(horizontal*1.31,q.y*.078));
 let grain=noise(q*11.);
 let variation=1.+(.31*(vein-.5)+.084*(grain-.5))*clarity+.12*(wear-.5);
 return colour*(variation+lime*joint);
}

// Course dimensions and half-widths in pane coordinates. Use the
// same openings for sunlit glazing and individual rooms after dark.
fn kovik_pane(k:f32)->vec4f {
 var pitch=vec2f(2.39,3.36);
 var halfPane=vec2f(.285,.295);
 if k==54. {pitch=vec2f(2.08,3.32);halfPane=vec2f(.282,.325);}
 if k==55. {pitch=vec2f(2.66,3.32);halfPane=vec2f(.226,.283);}
 if k==57. {pitch.x=3.64;halfPane=vec2f(.385,.31);}
 if k==58. {pitch=vec2f(3.24,4.48);halfPane=vec2f(.377,.35);}
 if k==59. {pitch=vec2f(1.62,4.06);halfPane=vec2f(.455,.363);}
 return vec4f(pitch,halfPane);
}
fn kovik_rooms(k:f32,p:vec3f,n:vec3f,fp:f32)->vec3f {
 let pane=kovik_pane(k);
 let u=dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.00001)));
 let uv=vec2f(u,p.y-select(22.25,42.69,k==59.))/pane.xy;
 let aa=clamp(.47*fp/pane.xy,vec2f(.008),vec2f(.405));
 let f=abs(fract(uv)-.5);
 let cover=1.-smoothstep(pane.zw-aa,pane.zw+aa,f);
 let mean=4.*pane.z*pane.w;
 let blur=smoothstep(.64,3.2,fp);
 let seed=floor(p.xz*.014);
 let suite=noise(floor(uv*vec2f(select(.5,.22,k==59.),1.))+seed);
 let bulb=noise(floor(uv)+vec2f(311.,151.));
 let level=smoothstep(.46,.69,.71*suite+.29*bulb);
 let shade=mix(vec3f(1.,.512,.213),vec3f(.52,.72,1.),smoothstep(.48,.86,bulb)*select(.26,.94,k>=57.));
 let mask=mix(cover.x*cover.y,mean,blur);
 return mix(shade*level,vec3f(.34,.227,.163),blur)*mask*mix(1.04,.21,blur);
}

// The house lots and roof ridges are geometry. Sashes, brick courses and
// office spandrels are filtered in metres to keep the upper city stable in flight.
fn kovik_surface(k:f32,albedo:vec3f,p:vec3f,n:vec3f,d:f32,fp:f32,sun:f32)->vec3f {
 let tangent=normalize(vec2f(n.z,-n.x)+vec2f(.00001));
 let u=dot(p.xz,tangent);
 if k==60. {
    let rib=abs(fract(u*2.9)-.5);
    let seam=abs(fract(p.y*4.6)-.5);
    let detail=1.-smoothstep(.07,.38,fp);
    let tile=mix(1.,.88+.23*noise(floor(vec2f(u*2.9,p.y*4.6)))-.16*(1.-smoothstep(.02,.13,seam))+.10*smoothstep(.3,.5,rib),detail);
    return land_radiance(albedo*tile,p,n,d,sun,3.5,albedo);
 }
 if k==59. {
    let uv=vec2f(u/1.62,(p.y-42.69)/4.06);
    let cell=abs(fract(uv)-.5);
    let mullion=curb_line(.5-cell.x,.029,fp*.58);
    let apron=smoothstep(.36-min(.15,fp*.21),.41+min(.15,fp*.21),cell.y);
    let r=facade_glass(p,n,albedo,sun,fp,true);
    let glass=r*(.93+.15*noise(floor(uv)*.47));
    let band=mix(max(mullion,apron),.25,smoothstep(.32,2.1,fp));
    return mix(glass,glass*.46+albedo*.12,band);
 }
 let pane=kovik_pane(k);
 let pitch=pane.xy;
 let halfPane=pane.zw;
 let uv=vec2f(u,p.y-22.25)/pitch;
 let f=abs(fract(uv)-.5);
 let aa=clamp(.47*fp/pitch,vec2f(.002),vec2f(.39));
 let cover=1.-smoothstep(halfPane-aa,halfPane+aa,f);
 let surround=1.-smoothstep(halfPane+.038-aa,halfPane+.038+aa,f);
 let avg=4.*halfPane.x*halfPane.y;
 let blur=smoothstep(.49,2.44,fp);
 let mask=mix(cover.x*cover.y,avg,blur);
 let casing=mix(surround.x*surround.y,avg+.074,blur);
 let frames=select(vec3f(.64,.605,.518),vec3f(.075,.084,.085),k>=57.);
 let bars=1.-smoothstep(vec2f(.009)-aa,vec2f(.017)+aa,f);
 let wood=max(bars.x,bars.y)*(1.-smoothstep(.07,.48,fp));
 let lintel=1.-smoothstep(.01,.043+min(.2,fp*.25),abs(fract(uv.y)-.168));
 let finish=albedo*(.92+.16*noise(vec2f(u,p.y)*.28))*(1.-.24*lintel*(1.-blur));
 let plaster=land_radiance(mix(finish,frames,casing),p,n,d,sun,3.5,albedo);
 let cell=mix(noise(floor(uv)+floor(p.xz*.021)),.5,blur);
 let facing=select(sat(dot(n,g.sun.xyz))*sun,0.,no_direct_sun());
 let aperture=vec3f(.02,.044,.066)*(.56+cell)*(1.+facing*.35);
 let sash=frames*(.135+.68*facing);
 return mix(plaster,mix(aperture,sash,wood),mask);
}
// Integrate in the aircraft frame. The opaque pass stops at the actual
// visible skin, the sky pass tests the back of the local bounding box.
fn condensate(p:vec3f)->f32 {
 let pulse=g.pulse;
 let z=p.z;let x=abs(p.x);let t=g.eye.w;
 // Skip the three 3-D noise lookups outside the exact support of
 // the wing volume. A single welded pulse still needs the larger box.
 let u=sat((x-1.15)/6.54);
 let lip=-4.6+u*6.92;
 let chord=(z-lip)/(7.87-6.41*u);
 if pulse.x+pulse.y<=.005 && (x<=.72 || x>8.30 || chord< -.13 || chord>1.31) {
    return 0.;
 }
 // The octave weights bound |vapor| by (.61+.32+.18)/2 = .555.
 // Test the supports BEFORE the dependent noise reads and the angular lobes.
 // Keep the box, lattice, jitter, accumulated positions and fragment depth.
 let wing=sat(g.aero.x);
 let top=select(-1.,1.,g.engine.w>=0.);
 let base=(p.y-(.39-.59*u))*top;
 let wingHere=wing>.006 && x>1.03 && x<8.21 && chord> -.35 && chord<.632+.57*wing
             && base> -.59-.81*wing && base<.89+2.12*wing;
 let yy=p.y+(z-1.)*clamp(g.aero.y,-.28,.28);
 let slip=clamp(g.aero.z,-.14,.14);
 let r=length(vec2f(p.x-z*slip,yy*1.18));
 let plume=z-4.5-3.*pulse.z;
 let shock=pulse.x+pulse.y>.005;
 let wake=shock && pulse.y>0. && plume> -2.01 && plume<6.01 &&
          abs(r-5.14-.38*plume-.83*pulse.z)<3.47;
 // The angle term in front lies between .94*r and 1.32*r, and
 // |lobe| <= .64. The remaining offsets depend only on the frame.
 let advance=1.55*pulse.z-.68*pulse.x+.38*sin(t*9.+pulse.w);
 let pad=.64*(.48+pulse.z)+.555*(1.58+2.48*pulse.z);
 let dz=z+2.94-advance;
 let cone=shock && pulse.x>0. && z<11.61 && r>.67 && r<10.40 &&
          dz>.94*r-pad-.22 && dz<1.32*r+pad+2.42;
 if !wingHere && !wake && !cone {return 0.;}
 let a=vec3f(p.xy,z-t*10.);
 let ripple=noise3(a*.53+pulse.w);
 let grit=noise3(a*1.39+ripple);
 let curl=noise3(a*3.81+grit);
 let vapor=(ripple-.5)*.61+(grit-.5)*.32+(curl-.5)*.18;
 var d=0.;
 if wake || cone {
    // The lip sweeps aft, conforms to the broad lifting body, then peels
    // away in uneven lobes. Avoid a permanent solid cone at high Mach.
    let theta=atan2(yy,p.x+.00001);
    let lobe=.41*cos(theta*3.+pulse.w+t*3.)+.23*sin(theta*7.-t*3.2);
    if cone {
    let sweep=abs(cos(theta));
    let front=-2.94+advance+r*(1.32-.38*sq(sweep))+lobe*(.48+pulse.z);
    let delta=z-front+vapor*(1.58+2.48*pulse.z);
    let rim=1.-smoothstep(5.6,8.36,r+vapor*2.5+lobe);
    let hole=smoothstep(.68,1.68,r);
    let inner=smoothstep(-.21,.38,delta)*(1.-smoothstep(.54,2.96+vapor,delta));
    let cut=smoothstep(-.26,.085,vapor+.132-pulse.z*(.4+.19*sin(6.*theta+z)));
    let cap=1.-smoothstep(7.4,11.6,z);
    d+=pulse.x*hole*rim*inner*cut*cap*(.48+vapor*.93);
    }
    if wake {
    let shell=abs(r-5.14-.38*plume-.83*pulse.z-1.6*vapor-lobe);
    d+=pulse.y*smoothstep(-2.,1.,plume)*(1.-smoothstep(1.,6.,plume))*(1.-smoothstep(.14,1.93,shell))*smoothstep(-.035,.29,vapor)*.35;
    }
 }
 if wingHere{

    // Two shoulder arches open into short, swept fans. The lateral
    // displacement separates left and right without moving the solid wing.
    let side=select(-1.,1.,p.x>0.);
    let phase=side*1.73+z*1.29-t*5.7;
    let skew=side*clamp(g.aero.z*1.4+g.controls.y*.17,-.26,.26);
    let q=chord+.035*sin(phase)+vapor*.17;
    let span=smoothstep(1.04,1.97,x)*(1.-smoothstep(5.33,7.73,x+vapor*.84));
    let fan=smoothstep(-.067,.125,q)*(1.-smoothstep(.22+.19*wing,.5+.57*wing,q));
    let rise=smoothstep(-.03,.35,q);
    let dx=x-(2.12+1.55*rise+.38*q+skew);
    let arch=exp(-.43*dx*dx);
    let thickness=.14+(.33+.57*arch)*wing;
    let lift=.146+.09*wing+rise*wing*(.29+.84*arch);
    let center=lift+vapor*(.21+.69*rise)+.092*sin(phase)*rise;
    let falloff=1.-smoothstep(.057,thickness,abs(base-center));
    let fringe=smoothstep(-.15,.17,vapor+.19-.42*q+.17*arch-.095*u);
    let striae=.5+.5*cos((base-lift)*6.+u*8.+vapor*5.);
    let ridge=(1.-smoothstep(.045,.36,abs(base-.22-.19*rise)))*(1.-smoothstep(.07,.31,abs(q-.1)));
    d+=wing*span*(1.+skew)*(fan*falloff*(.12+1.51*fringe+vapor+.15*striae)+.53*ridge);
 }
 return max(0.,d);
}
struct MistPixel { @location(0) color:vec4f, @builtin(frag_depth) z:f32 }
fn mist_volume(rd:vec3f,stop:f32,px:vec2f)->MistPixel{
 let basis=transpose(g.body);
 let eye=(basis*vec4f(g.eye.xyz,0.)).xyz;
 let v=(basis*vec4f(rd,0.)).xyz;
 let inv=1./select(vec3f(.00001),v,abs(v)>vec3f(.00001));
 // Wing condensation is confined to a thin volume above the lifting
 // surfaces. Only the expanding shock and shed cloud need the large box.
 let wing_only=g.pulse.x+g.pulse.y<=.005;
 let lower=select(vec3f(-10.,-8.5,-6.3),vec3f(-8.51,-2.79,-5.65),wing_only);
 let upper=select(vec3f(10.,8.5,15.),vec3f(8.51,3.17,5.86),wing_only);
 let a=(lower-eye)*inv;
 let b=(upper-eye)*inv;
 let lo=min(a,b);let hi=max(a,b);
 let start=max(max(lo.x,lo.y),max(lo.z,0.));
 let end=min(min(hi.x,hi.y),min(hi.z,stop));
 if start>=end {return MistPixel(vec4f(0.),0.);}
 let steps=select(42,i32(clamp(ceil((end-start)*2.6),9.,38.)),wing_only);
 let dt=(end-start)/f32(steps);
 let offset=.18+.64*textureSampleLevel(noise_tex,repeat_samp,(floor(px)+.5)/256.,0.).r;
 var p=eye+v*(start+dt*offset);
 var remain=1.;var col=vec3f(0.);
 let to_sun=(basis*vec4f(g.sun.xyz,0.)).xyz;
 let night=at_night();
 // Twilight: no solar glare or rim. The vapour stays visible, lit by the
 // twilight sky through horizon() instead of the zero sun colour.
 let dim=no_direct_sun() && !night;
 let glare=select(pow(sat(dot(rd,g.sun.xyz)),5.),0.,dim);
 let moist=1.+.127*g.climate.x;
 let sun=select(sunColor(),horizon()*2.,dim);
 for (var i=0;i<steps;i++){
    let d=condensate(p);
    if d>.003{
       // Rim scatter follows the actual direction of the sun. Dense
       // pockets under a lifting surface dim before the thin outer strands.

       let extinction=1.-exp(-d*dt*1.15*moist);
       if !night {
       let face=select(dot(normalize(vec3f(p.xy,.34)),to_sun),0.,dim);
       let silhouette=smoothstep(.04,.31,d)*(1.-smoothstep(.32,.79,d));
       let selfShade=select(0.,.105*sat(d)*sat(1.2-p.y*.53),wing_only);
       let light=sat(.36+p.y*.043+.42*glare+.197*(1.-d)+.162*face-selfShade);
       let c=mix(vec3f(.261,.343,.46),vec3f(1.37,1.45,1.52)*sun,light)
           +sun*(.24+.37*glare)*silhouette*sat(face);
       col+=c*remain*extinction;
       }
       remain*=1.-extinction;
    }
    p+=dt*v;
    if remain<.025{break;}
 }
 let clip=g.vp*vec4f(g.eye.xyz+rd*end,1.);
 return MistPixel(vec4f(select(col/max(.00001,1.-remain),NIGHT_CLOUD*(.85+.45*remain),at_night()),1.-remain),sat(clip.z/clip.w));
}
@fragment fn mist_fs(input:Quad)->MistPixel{
 let fog=mist_volume(ray_direction(input.uv),1e4,input.clip.xy);
 if fog.color.a<.002 {discard;}
 return MistPixel(vec4f(tonemap(fog.color.rgb).rgb,fog.color.a),fog.z);
}
struct Eddy{
 @builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) gain:vec2f
}
@vertex fn eddy_vs(t:TrailIn,@builtin(vertex_index) idx:u32)->Eddy {
 let uv=corner(idx);
 let u=.5+.5*uv.x;
 let a=t.anchor.xyz;let b=t.track.xyz;
 let dir=normalize(b-a);
 let center=mix(a,b,u);
 let side=normalize(cross(dir,g.eye.xyz-center)+vec3f(1e-6));
 let width=mix(t.anchor.w,t.track.w,u);
 let p=center+side*uv.y*width+dir*uv.x*min(width*.46,length(b-a)*.21);
 return Eddy(g.vp*vec4f(p,1.),uv,vec2f(mix(t.flow.x,t.flow.y,u),mix(t.flow.z,t.flow.w,u)));
}
@fragment fn eddy_fs(s:Eddy)->@location(0) vec4f{
 let n=noise(vec2f(s.gain.y*.72,s.uv.y*1.3+g.eye.w));
 let edge=abs(s.uv.y+.21*(n-.5));
 let roll=s.gain.y*1.17-g.eye.w*3.2;
 let curl=.49*sin(roll+2.68*n);
 let braid=exp(-31.*sq(s.uv.y-curl));
 let shear=exp(-16.*sq(s.uv.y+.64*curl));
 let depth=(.70*exp(-4.3*edge*edge)+.27*braid+.16*shear)*(1.-smoothstep(.57,1.,abs(s.uv.x))*.58);

 // Twilight: sky-lit vortex core instead of the zero sun colour.
 let light=mix(vec3f(.66,.78,.86),select(sunColor()*1.18,horizon()*2.,no_direct_sun() && !at_night()),.5+.35*n);
 return vec4f(select(light,tonemap(NIGHT_CLOUD*(1.+.5*n)).rgb,at_night()),sat(s.gain.x*depth*(.62+.59*n)));
}
// Shared by the animated folds and the plume volume.
fn arcSocket(side:f32)->vec3f{return vec3f(side*.925,0.,6.32);}
fn arcJetTurn(q:vec3f,side:f32,bend:f32)->vec3f{
 let tilt=(.267*g.controls.x+.077*g.controls.y*side)*bend;
 let steer=.032*g.controls.z*bend;
 let yz=rotate(q.yz,tilt);
 let xz=rotate(vec2f(q.x,yz.y),steer);
 return vec3f(xz.x,yz.x,xz.y);
}
fn articulate(v:MeshIn)->Surface{
 var p=v.p;var n=v.n;
 let w=abs(p.x);let sign_x=sign(p.x);
 if v.part>=20. {
   let pos=(g.body*vec4f(p,1.)).xyz;
   return Surface(g.vp*vec4f(pos,1.),pos,(g.body*vec4f(n,0.)).xyz,v.c,p,v.part,vec2f(0.));
 }else if v.part==15.{
   // Each shell is rigid. All passes use the same body-space pivot.
   let hinge=g.tail.zw;
   let angle=select(g.tail.x,g.tail.y,p.x>0.);
   p=vec3f(p.x,rotate(p.yz-hinge,angle)+hinge);
   n=vec3f(n.x,rotate(n.yz,angle));
 }else if v.part>=3.&&v.part<9.{
   let i=u32((v.part-3.)/2.);
   let side=select(select(1.,-1.,i==1u),0.,i==0u);
   let pivot=vec3f(side*1.7,-.27,select(1.02,-5.13,i==0u));
   let fold=1.-smoothstep(.015,.985,g.controls.w);
   let stroke=g.gear[i]+.213*fold*fold-select(.0,.10,i==0u);
   let len=select(1.33,1.43,i==0u);
   p-=pivot;
   if (u32(v.part)-3u)%2u==1u{
     let a=-g.gear.w/select(.4,.3,i==0u);
     let v2=rotate(p.yz+vec2f(len,0.),a);
     p=vec3f(p.x,v2.x-len+stroke,v2.y);n=vec3f(n.x,rotate(n.yz,a));
   }else{p.y*=1.-stroke/len;}
   if i==0u{
      p=vec3f(p.x,rotate(p.yz,1.74*fold));n=vec3f(n.x,rotate(n.yz,1.74*fold));
   }else{
      p=vec3f(rotate(p.xy,-side*1.89*fold),p.z);n=vec3f(rotate(n.xy,-side*1.89*fold),n.z);
   }
   p+=pivot;p.y+=select(.087,.204,i==0u)*fold;
 }else if v.part==9.{
   // Lock the entire zigzag joint. Rotate only the folded ends.
   let pin=arcSocket(sign_x);
   let bend=smoothstep(6.32,6.71,p.z);
   let flex=(.13*g.power.z-.031*g.power.y)*bend;
   p-=pin;
   p=arcJetTurn(vec3f(p.xy*vec2f(1.,1.+flex),p.z),sign_x,bend)+pin;
   n=arcJetTurn(n,sign_x,bend);
 }else if v.part==10.||v.part==13.{
   let pin=vec2f(1.01,.531);
   let a=-1.013*smoothstep(.02,.99,g.climate.w);
   if v.part==10.{
     p=vec3f(p.x,rotate(p.yz-pin,a)+pin);
     n=vec3f(n.x,rotate(n.yz,a));
   }else{
     // A rod follows the actual lid point, with the bottom socket fixed.
     let upper=vec2f(.91,1.727);
     let lower=vec2f(.961,.908);
     let top=rotate(upper-pin,a)+pin;
     let axis=upper-lower;
     let weight=sat(dot(p.yz-lower,axis)/dot(axis,axis));
     let twist=atan2(top.y-lower.y,top.x-lower.x)-atan2(axis.y,axis.x);
     let r=rotate(p.yz-mix(lower,upper,weight),twist);
     p=vec3f(p.x,mix(lower,top,weight)+r);
     n=vec3f(n.x,rotate(n.yz,twist));
   }
 }else if v.part==11.||v.part==12.{
   let nose=v.part==12.;
   let pin=vec2f(sign_x*select(.655,.399,nose),select(-.675,-.59,nose));
   let a=sign_x*select(-.834,1.24,nose)*smoothstep(.002,.32,g.controls.w);
   p=vec3f(rotate(p.xy-pin,a)+pin,p.z);
   n=vec3f(rotate(n.xy,a),n.z);
 }else if p.y>.8&&w>1.68&&p.z>4.58{
   // Keep the tips of the swept vertical tails rigid while the moving
   // portion follows its swept hinge. Transform both skin and trim.
   let hinge=4.59+.317*p.y;
   let a=.283*g.controls.z*smoothstep(.8,1.14,p.y);
   if p.z>hinge{
     let hinge_x=sign_x*(1.415+.521*p.y);
     let xz=rotate(vec2f(p.x-hinge_x,p.z-hinge),a);
     p=vec3f(xz.x+hinge_x,p.y,xz.y+hinge);
     let rn=rotate(n.xz,a);
     n=vec3f(rn.x,n.y,rn.y);
   }
 }else if w>2.23&&abs(p.y)<.4 {
   let edge=4.52-(w-1.33)*.17;
   let hinge=edge-(1.-.112*(w-1.3))*1.97;
   if p.z>hinge && p.z<=edge+.15{
     let droop=smoothstep(.25,1.,g.controls.w)*(1.-smoothstep(4.8,6.6,w));
     let command=select(g.flap.x,g.flap.y,p.x>0.);
     let a=smoothstep(2.23,2.86,w)*clamp(command+.113*droop*(1.-sat(abs(command)/.4363323)),-.4363323,.4363323);
     let pivot=vec2f(-.051*(w-4.5),hinge);
     p=vec3f(p.x,rotate(p.yz-pivot,a)+pivot);
     n=vec3f(n.x,rotate(n.yz,a));
   }
 }
 let l=(g.body*vec4f(p,1.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,v.c,select(p,v.p,v.part==15.||v.part==9.),select(v.part,0.,v.part==15.),vec2f(0.));
}
@vertex fn air_vs(v:MeshIn)->Surface{return articulate(v);}
@vertex fn shadow_vs(v:MeshIn)->@builtin(position) vec4f{return g.light*vec4f(articulate(v).p,1.);}
fn band(x:f32,w:f32,aa:f32)->f32{return 1.-smoothstep(w,w+aa,abs(fract(x+.5)-.5));}
fn brdf(n:vec3f,v:vec3f,l:vec3f,rough:f32,f0:vec3f)->vec3f{
 let h=normalize(v+l);let nh=sat(dot(n,h));let nv=max(.001,dot(n,v));let nl=max(.001,dot(n,l));
 let a2=sq(rough*rough);let k=sq(rough+1.)*.125;
 let d=a2/(PI*sq(nh*nh*(a2-1.)+1.));
 let f=f0+(1.-f0)*pow(1.-sat(dot(v,h)),5.);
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
@fragment fn air_fs(s:Surface)->@location(0) vec4f{
 let p=s.local;let x=abs(p.x);let z=p.z;
 let v=normalize(g.eye.xyz-s.p);
 let normal=select(normalize(cross(dpdx(s.p),dpdy(s.p))),normalize(s.n),length(s.n)>.1);
 let n=select(-normal,normal,dot(normal,v)>0.);
 // Twilight: no shadow-map sample, shadow ray or solar key, lobe or
 // highlight. Sky fill, reflections and lamps stay. Night is unchanged.
 let nosun=no_direct_sun();
 let l=g.sun.xyz;let nl=select(sat(dot(n,l)),0.,nosun && !at_night());
 var sunMask=1.;
 var vis=0.;
 if !nosun {
    sunMask=fuselage_sun(s.p,n,nl);
    vis=sunMask*(1.-.96*g.atmosphere.z)*sun_visibility(g.origin.xyz+s.p);
    if g.optics.x>.5 {vis*=town_sun(s.p+g.origin.xyz,0.);}
    else {vis*=district_shadow(s.p);}
 }
 let evening=(1.-smoothstep(.16,.58,l.y))*(1.-.74*sat(g.climate.x));
 let r=reflect(-v,n);let nv=sat(dot(n,v));
 if s.part>=20. {
    let base=s.paint.rgb*s.paint.rgb;
    if s.paint.w>2.5 {return tonemap(s.paint.rgb*1.6);}
    let metal=s.paint.w>.5;
    let lens=s.paint.w>1.5;
    let hemi=.32+.20*n.y;
    let key=mix(vec3f(1.1,.61,.32),vec3f(1.19,1.11,1.),g.sun.w);
    let fresnel=pow(1.-nv,4.);
    let spec=pow(sat(dot(r,l)),select(28.,95.,metal))*vis;
    var c=base*(late_fill()*vec3f(.76,.88,1.)*hemi+key*nl*vis)+key*spec*select(.11,.5,metal);
    c+=vec3f(.53,.72,.94)*sat(r.y+.2)*(fresnel*.14+select(.008,.071,lens));
    if at_night(){c=base*vec3f(.022,.034,.065)*hemi+vec3f(.01,.019,.032)*fresnel;}
    return tonemap(c);
 }
 let alloy=abs(s.paint.w-2.)<.35;
 let glass=s.part==2.;
 let panel=s.part==0.&&s.paint.w<2.5;
 let enamel=s.paint.w<1.5;
 let rubber=abs(s.paint.w-7.)<.35;
 let aft=s.part==9.||s.part==14.;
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
 let seam=max(band(uv.x,.0027,aa.x),band(uv.y,.0033,aa.y));
 let bevel=max(band(uv.x-.005,.0025,aa.x),band(uv.y-.006,.0035,aa.y));
 let pitch=uv.y*10.;
 let rivets=band(uv.x-.024,.007,aa.x)*band(pitch,.064,aa.y*10.);
 let grain=noise(floor(uv)*.41);
 let variation=noise(vec2f(uv.x*96.,uv.y*13.));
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
   c*=1.+.105*(grain-.5)+(.156*bevel-.474*seam-.504*rivets)*detail;
 }
 // Vary satin vs polished trim with the actual plate finish. The subtle
 // cool/warm change across adjacent metal panels avoids uniform grey chrome.
 let silver=alloy&&s.part==1.&&z<6.51;
 if silver{
   c*=mix(vec3f(.893,.957,1.08),vec3f(1.047,.98,.919),grain);
 }
 let polish=sat(metal+chrome);
 let satin=select(.362,.309-.081*sat(c.g),silver);
 let rough=select(select(select(.31,satin,alloy)+.094*(grain-.5)+.092*(variation-.5)*detail,.812,rubber),.143,glass);
 var env=mix(vec3f(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r.y));
 let drift=marine_drift()*.00038;
 let distant=.39*noise(r.xz*4.12-drift)+.14*noise(r.xz*11.4-drift*2.76);
 env+=smoothstep(.21,.464,distant)*sat(r.y*12.)*.39;
 // Broad horizon reflection plus a narrow clearcoat highlight. The grain
 // fades as soon as a screen pixel can no longer resolve the brushing.
 env+=vec3f(.43,.482,.53)*exp(-abs(r.y-.044)*18.);
 let f0=mix(vec3f(.044),c,polish);
 let fs=f0+(1.-f0)*pow(1.-nv,5.);
 // Keep broad skylight in shade but remove the solar lobe from
 // reflections behind an occluder. Low sun casts a crisp warm key.
 let skyReach=sat(n.y*.57+.5);
 let occluded=(1.-sunMask)*smoothstep(.018,.161,nl);
 let fill=late_fill()*(.087+.246*skyReach)*vec3f(.76,.88,1.)*(1.-.31*evening)*(1.-.29*occluded);
 let key=sunColor()*nl*vis*(1.04+1.12*evening);
 let sunLobe=sat(dot(r,l));
 let blocked=1.-vis;
 env=max(vec3f(.0),env-sunColor()*blocked*(.454*pow(sunLobe,23.)+.81*pow(sunLobe,162.)+1.02*pow(sunLobe,920.)));
 env*=(1.-.38*occluded)*(1.-.27*evening);
 var color=c*(fill+key)*(1.-polish*.69);
 color+=env*fs*(.94-.36*rough);
 color+=min(brdf(n,v,l,rough,f0),vec3f(3.8))*sunColor()*nl*vis*1.71;
 if enamel||alloy{
   let coat=.048+.332*pow(1.-nv,3.);
   let clear=pow(sat(dot(r,l)),249.);
   color+=coat*(env*.78+sunColor()*vis*clear*4.1);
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
   let broad=.16+.37*skyReach+.23*sat(r.y)+.11*pow(1.-nv,2.);
   let bandSky=pow(sat(1.-abs(r.y-.15)),8.);
   let brushedLight=(.027+.21*bandSky)*(.18+.82*skyReach);
   let seamShade=1.-.24*(1.-smoothstep(.017,.093,abs(x-.925)));
   let brushedWear=.83+.17*noise(vec2f(x*5.,z*11.));
   let soot=1.-.31*smoothstep(6.21,7.09,z);
   let skyLight=mix(vec3f(.79,.84,.94),vec3f(1.,.97,.89),skyReach);
   let satinMetal=c*brush*soot*brushedWear*(broad*skyLight+key*.38);
   color=satinMetal+(brushedLight*skyLight+min(vec3f(.42),color)*.16)*smoothstep(.03,.19,c.g);
   color*=seamShade;
   if s.part==9. {
      let folded=abs(x-.925);
      let border=abs(z+.46*folded-7.161);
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
 if glass{
   let tint=mix(vec3f(.009,.026,.045),vec3f(.126,.086,.044),pow(1.-nv,1.6));
   color=tint+env*(.13+.26*pow(1.-nv,2.))+vec3f(.95,.56,.22)*vis*pow(sat(dot(r,l)),356.);
 }
 if at_night(){
    // Cool diffuse skylight on upward faces, narrow highlights on curved
    // metal. Compress bright reflected windows without lifting black paint.
    let coat=.024+.033*polish+.084*pow(1.-nv,3.);
    let reflected=night_air_reflection(s.p+g.origin.xyz,n,r,min(.94,rough+.27));
    // A narrow cool bank of skylight picks out the shoulder of the
    // fuselage. Use world normals so roll moves the highlights across it.
    let horizonBand=exp(-abs(r.y-.14)*22.)*polish*skyReach;
    let skyKey=sat(dot(n,normalize(vec3f(-.68,.76,.14))));
    let diffuse=.042+.33*pow(skyReach,4.)+.67*pow(skyKey,3.);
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
 }
 if (!at_night() && abs(s.paint.w-4.)<.2)||abs(s.paint.w-6.)<.2{color+=c*(2.+3.*pow(max(0.,sin(g.eye.w*6.28)),20.));}
 // The dark backplate and inset tiles receive no emission in dry flight.
 if s.part==9. && (s.paint.w==9. || s.paint.w==12.) {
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
    color=select(reflected,color*.14,at_night())+ramp*heat*gain*sideFade;
    if !inner {
       let depth=z+.17*abs(local.x)+.032*(noiseShimmer-.5);
       let recess=1.-smoothstep(.49,.73,abs(local.x));
       let rail=1.-smoothstep(.18,.23,bar);
       let hotEdge=1.-smoothstep(6.51,6.96,depth);
       let thinCore=exp(-sq((depth-6.65)*10.1))*recess;
       let coreColor=mix(vec3f(.74,.026,.005),vec3f(1.,.243,.014),thinCore);
       color+=heat*coreColor*ember*(hotEdge*.33+thinCore*select(1.63,.62,at_night()))*(.76+line*.5);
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
 let grazing=pow(1.-nv,3.);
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
 let land=vec3f(.042,.086,.101);
 let sky=mix(land,skyBase(r),smoothstep(-.12,.09,r.y));
 let light=select(sat(dot(r,g.sun.xyz)),0.,at_night()||no_direct_sun());
 let haze=pow(light,37.)*.076+pow(light,470.)*1.83;
 let coat=mix(vec3f(.011,.041,.065),vec3f(.21,.108,.045),grazing)*select(1.,.076,at_night());
 // Keep the pilot visible at normal incidence. Approximate the second
 // interface by sampling the environment along the transmitted direction;
 // the actual interior still comes through via the existing alpha pass.
 let through=refract(-v,n,.667);
 let tint=vec3f(.49,.81,.913)*mix(horizon(),skyBase(through),smoothstep(.02,.6,through.y));
 let edge=pow(1.-nv,5.);
 let film=mix(vec3f(.79,.963,1.08),vec3f(1.09,.886,.715),smoothstep(.24,.86,1.-nv));
 let cloud=fbm(r.xz*2.8+r.y*4.-marine_drift()*.00038);
 let polish=sky*(.14+.31*grazing+.24*edge)+sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r.y*4.));
 let sheen=.212+.426*grazing+.284*edge+.293*smoothstep(.82,.999,light);
 return vec4f(tonemap(coat+polish*film+tint*.052*(1.-edge)).rgb,sat(sheen));
}

// Integrate a short angular exposure analytically instead of strobing
// opaque blades on a 30 Hz display. Each opposite pair shares a direction.
@fragment fn rotor_fs(s:Surface)->@location(0) vec4f {
 let corner=sign(s.local.xz);
 let q=s.local.xz-corner*vec2f(1.88,1.52);
 let r=length(q);
 let edge=max(.006,fwidth(r));
 let disk=smoothstep(.08,.12,r)*(1.-smoothstep(1.21-edge,1.21+edge,r));
 let phase=corner.x*corner.y*(g.eye.w*28.+.48)+corner.x*.71+corner.y*.32;
 let blade=abs(rotate(q,-phase-.12*r*r).y);
 let width=.078+.32*r;
 let sweep=1.-smoothstep(.06,width,blade);
 let paint=smoothstep(1.09,1.115,r)*(1.-smoothstep(1.15,1.18,r));
 let col=mix(vec3f(.018,.024,.031),vec3f(.87,.34,.027),paint);
 let alpha=disk*(.058+.34*sweep+.11*(1.-smoothstep(.12,.38,r)));
 return vec4f(tonemap(col*select(.04,.52+.45*g.sun.w,!at_night())).rgb,alpha);
}
@group(2) @binding(0) var reflected:texture_2d<f32>;
struct Survey{
 @location(0) p:vec3f, @location(1) type_normal:vec4i, @location(2) u:f32,
 @location(3) vw:vec2i, @location(4) info:f32,
}
fn unpack_survey(vertex:Survey)->MeshIn{
 let tag=vertex.type_normal.w;
 let n=vertex.type_normal.xyz;
 let normal=select(vec3f(n)/127.,vec3f(.6,-.8,0.),all(n==vec3i(0)));
 return MeshIn(vertex.p,normal,vec4f(vertex.u,vec2f(vertex.vw)/1024.,vertex.info),select(f32(tag),3.5,tag==127));
}
@vertex fn district_vs(v:Survey)->@builtin(position) vec4f{return g.district*vec4f(v.p-g.origin.xyz,1.);}
// No moving models or local horizon gather on the coarse 32 m survey.
// Preserve the full coastline, sun mask and mountain silhouettes in mirrors.
@vertex fn ridge_vs(input:Survey)->Surface {
 let v=unpack_survey(input);
 let p=v.p-g.origin.xyz;
 // Twilight and night: the baked solar ridge mask casts no shadow.
 let painted=vec4f(0.,0.,0.,select(select(v.c.y,v.c.x,g.sun.w>.5),0.,no_direct_sun()));
 return Surface(g.vp*vec4f(p,1.),p,v.n,painted,v.p,0.,vec2f(0.));
}
// A common set of warped erosion channels, bedding planes and fracture
// lines on the two sides of the LOD transition. Project in three dimensions
// so even the steepest cliffs retain a grain at grazing view angles.
fn crags(p:vec3f,foot:f32)->vec3f{
 let t=vec2f(.77*p.x-.64*p.z,.81*p.y+.17*p.x+.072*p.z);
 let warp=noise(p.xz*.011+vec2f(p.y*.004))-.5;
 let q=t+vec2f(warp*14.,5.*warp);
 let fault=noise3(p*vec3f(.017,.016,.013));
 let joint=.54*noise(q*vec2f(.053,.014))+.46*fault;
 let gully=abs(joint-.44);
 let fold=abs(noise(vec2f(q.x*.021+joint*.58,q.y*.087+warp))-.49);
 let scree=noise3(p*.098+vec3f(warp));
 let grain=noise3(p*vec3f(.67,.88,.59));
 let cut=smoothstep(.014,.108,gully);
 let stone=.72+.34*cut+.63*(scree-.5)+.5*(fold-.21);
 let bands=noise(vec2f(.096*q.x,.37*q.y+1.18*scree));
 let fine=1.+(1.-smoothstep(.7,6.,foot))*(.59*(bands-.5)+.34*(grain-.5));
 // A long, tilted gneiss bed cut by two sets of steep joints.
 let bedrock=p.y+.26*p.x-.11*p.z+75.*noise3(p*.0037)+13.*fault;
 let layers=noise(vec2f(.049*bedrock,.007*q.x+fault*.25));
 let splits=abs(noise(vec2f(q.x*.043+warp,.005*p.y))-.49);
 let patina=mix(vec3f(.087,.105,.126),vec3f(.231,.204,.18),smoothstep(.14,.86,.37*layers+.41*joint+.22*fault));
 let ledge=1.-smoothstep(.03,.12,abs(layers-.48));
 return patina*stone*fine*(.72+.33*smoothstep(.012,.095,splits)+.10*ledge);
}
// A 320 m melt band follows elevation. A fixed, continuous offset lets
// nearby ridges share snowfields without a straight horizontal paint line.
// Keep in sync with Studio's snow_cover. No slope, camera, tile or time input.
const SNOW_BASE=1600.;
const SNOW_BAND=160.;
const SNOW_MARGIN=100.;
const SNOW_START=SNOW_BASE-SNOW_BAND-SNOW_MARGIN;
fn snow_coverage(xz:vec2f,height:f32)->f32{
 if height<=SNOW_START {return 0.;}
 if height>=SNOW_BASE+SNOW_BAND+SNOW_MARGIN {return 1.;}
 let mountain=noise(xz/815.);
 let bowl=noise(xz/173.+vec2f(17.,-9.));
 let drift=noise(xz/39.+vec2f(-4.,56.));
 let offset=SNOW_MARGIN*clamp(3.1*(.58*mountain+.28*bowl+.14*drift-.5),-1.,1.);
 return smoothstep(-SNOW_BAND,SNOW_BAND,height-SNOW_BASE-offset);
}
fn snowpack(p:vec3f,n:vec3f,variation:f32)->vec4f {
 let fold=noise3(p*.036+variation);
 let drifts=noise(p.xz*.015+vec2f(p.y*.026));
 let flake=noise3(p*vec3f(.17,.09,.18));
 let ice=mix(vec3f(.407,.524,.642),vec3f(.855,.88,.91),smoothstep(.21,.77,fold*.63+drifts*.37));
 let relief=1.-.34*(1.-smoothstep(.10,.62,n.y))*(.46+.54*fold);
 return vec4f(ice*relief*(.94+.14*flake),snow_coverage(p.xz,p.y));
}
// The low coastal terraces use the same height band in both terrain LODs.
// Preserve the cliffs above the tide line and feather into the dunes.
fn resort_sand(base:vec3f,p:vec3f,n:vec3f)->vec3f{
 if p.x< -805. || p.x>429. || p.z< -2410. || p.z> -1210. || p.y>6.8 {return base;}
 let drift=noise(p.xz*.043);
 let r=noise(p.xz*.121);
 let shelf=(1.-smoothstep(3.,5.85,p.y+1.33*(drift-.5)+.64*(r-.5)))
    *smoothstep(.924,.991,n.y)*smoothstep(-.42,.36,p.y);
 let sand=vec3f(.74,.56,.33)*(.77+.23*drift+.18*r)*(.52+.48*smoothstep(.26,1.95,p.y));
 return mix(base,sand,shelf);
}
fn ridge_color(p:vec3f,n:vec3f)->vec3f{
 let v=noise((p.xz+vec2f(p.y*.16,p.y*.10))*.015);
 let c=noise(p.xz*.0024);
 let rock=smoothstep(.166,.51,1.-n.y+.163*v);
 let grass=mix(vec3f(.082,.123,.051),vec3f(.011,.056,.033),smoothstep(.39,.66,.4*v+.6*c));
 let scale=length(p-g.origin.xyz-g.eye.xyz)*.0013;
 let clump=noise(p.xz*.049+vec2f(c,.08*p.y));
 let trees=mix(.87+.29*c,.49+.92*clump,smoothstep(.09,.38,v)*(1.-smoothstep(700.,1120.,p.y)));
 let ridge=mix(grass*trees,crags(p,scale)*(.65+.48*v+.31*c),rock);
 var stone=ridge;
 if p.y>SNOW_START{
    let snow=snowpack(p,n,v);
    stone=mix(ridge,snow.rgb,snow.a);
 }
 return resort_sand(mix(vec3f(.50,.376,.198),stone,smoothstep(.55,5.8,p.y+2.*c)),p,n);
}
// Secondary cleavages split the sunlit and shaded sides of an arête.
// Filter subpixel fissures and keep water, snow fields and lowlands smooth.
fn rock_face(p:vec3f,n:vec3f,fp:f32)->vec3f{
  let alpine=smoothstep(540.,1600.,p.y)*smoothstep(.018,.31,1.-n.y);
  if alpine<.01 || fp>15. {return n;}
  let joint=vec3f(.684,.323,-.655);
  let fault=vec3f(-.269,.522,-.796);
  let v=vec2f(dot(joint,p),dot(fault,p));
  // Aperiodic fracture patches affect light only. The undisturbed survey
  // normal drives rock and canopy coverage. Snow depends on elevation alone.
  let bend=noise3(p*.009)-.5;
  let edge=vec2f(noise(v*vec2f(.048,.019)+bend*1.8),
                 noise(rotate(v,.81)*vec2f(.021,.064)-bend*1.4))-.5;
  let chisel=joint*edge.x+fault*edge.y;
  return normalize(n+(chisel-n*dot(n,chisel))*(.33*alpine*(1.-smoothstep(2.,15.,fp))));
}
fn night_rock(p:vec3f,n:vec3f,eye:vec3f)->vec3f{
 let rock=ridge_color(p,n);
 let snow=snow_coverage(p.xz,p.y);
 let base=rock*vec3f(.011,.021,.043)*(.7+.3*n.y);
 if snow<=0. {return base;}
 let amount=sat(dot(n,MOON))*moon_strength()*snow;
 let facets=noise3(p*.021);
 let ice=pow(sat(dot(reflect(-eye,n),MOON)),49.)*smoothstep(.29,.77,facets);
 // Halfway between the ambient-only and the moonlit snow in linear light.
 let ambient=rock*vec3f(.012,.028,.064)*(.7+.3*n.y);
 let lit=base+vec3f(.57,.74,1.)*amount*(rock*(.048+.073*facets)+.23*ice);
 return mix(lit,ambient,.5*snow);
}
fn moon_water(r:vec3f,nv:f32)->vec3f{
 let fresnel=pow(1.-sat(nv),3.);
 let shine=sat(dot(r,MOON));
 let flash=(.033*pow(shine,88.)+.52*pow(shine,1470.))*moon_strength();
 return vec3f(.00036,.0011,.0023)+skyBase(r)*(.047+.16*fresnel)+vec3f(.62,.77,1.)*flash;
}
// Reuse the apron joints and aggregate on downtown hardscape.
fn slab_finish(p:vec2f,fp:f32)->f32{
 let slab=abs(fract(p*.25)-.5);
 let joint=1.-smoothstep(.003,.014+fp*.095,min(slab.x,slab.y));
 return .728+.15*noise(p*1.32)-.17*joint*(1.-smoothstep(.4,2.,fp));
}
fn city_floor(base:vec3f,p:vec3f,fp:f32)->vec3f{
 if p.x<512.||p.x>4550.||p.z< -5600.||p.z> -510.||p.y<1. {return base;}
 let grid=(p.xz+vec2f(2048.,7168.))/64.;
 let cell=vec2u(grid);
 let sub=vec2u(fract(grid)*6.);
 let bit=sub.x+6u*sub.y;
 let flags=blocks[arrayLength(&blocks)-16384u+cell.x+128u*cell.y].zw;
 if (u32(select(flags.x,flags.y,bit>=18u)) & (1u<<(bit%18u)))==0u{return base;}
 return vec3f(.29,.28,.26)*slab_finish(p.xz,fp);
}
// Both the permanent survey and the streaming tiles use the same paving.
// No dependency on residency of a nearby tile, including in the mirror.
fn hills(s:Surface)->vec4f{
 let n=normalize(s.n);let p=s.local;
 let q=p.xz-g.pavement[0].xy;
 let airport=abs(q.x+150.)<710. && abs(q.y)<2210. && p.y>20.;
 let footprint=max(.01,length(fwidth(s.local)));
 if at_night(){
    if airport || all(abs(p.xz-vec2f(2496.,-3072.))<vec2f(2048.,2560.)) {return tonemap(fog(night_scene(s,p,n,footprint),s.p));}
    return tonemap(fog(night_rock(p,n,normalize(g.eye.xyz-s.p)),s.p));
 }
 var rock=city_floor(ridge_color(p,n),p,footprint);
 if airport {rock=runway(rock,q,.5,length(s.p-g.eye.xyz),footprint);}
 // No direct sun (twilight): no direct term, no cloud shadow projected
 // along a below-horizon sun. The sky fill below is unchanged.
 let nosun=no_direct_sun();
 var direct=0.;
 var cloud=1.;
 if !nosun {
    direct=sat(dot(n,g.sun.xyz))*(1.-.97*s.paint.w);
    cloud=1.-.52*smoothstep(.42,.72,noise((p.xz+g.sun.xz*(2600.-p.y)/max(.02,g.sun.y))*.0005));
 }
 let dusk=twilight();
 let lit=rock*(1.-s.paint.w*.2)*(sunColor()*(direct*(1.19+.64*dusk)*cloud)+late_fill()*vec3f(.184,.225,.266)*(.67+.33*n.y)*(1.-dusk*(.51-.31*direct)));
 return tonemap(fog(lit,s.p));
}
@fragment fn ridge_fs(s:Surface)->@location(0) vec4f{return hills(s);}
@fragment fn mirror_ridge_fs(s:Surface)->@location(0) vec4f{if s.local.y<0.{discard;}return hills(s);}
// Direct sun and reflected skylight have different visibility. Keep a dim
// sky in the umbra and soften the transition across the penumbra.
fn water_light(exposure:f32)->f32{
 return mix(.18,1.,smoothstep(.045,.83,exposure));
}
fn water_shadow(p:vec3f)->f32{
 // A below-horizon sun would march every ray into the terrain.
 if no_direct_sun() {return 0.;}
 if !period_has(PERIOD_SUNSET_RIDGES) || g.optics.x>=0. {return ridge_eclipse(p);}
 // Economy has no scene rays. A few height samples at water vertices
 // approximate the silhouette of the mountains.
 var shade=0.;
 var t=36.;
 for(var i=0;i<8;i++){
    let q=p+g.sun.xyz*t;
    if any(abs(q.xz)>vec2f(24574.)){break;}
    let width=2.+.022*t;
    shade=max(shade,smoothstep(-width,width,bed(q.xz)-q.y-1.55));
    t*=2.12;
 }
 return shade;
}
// Short crests cross the depth contours toward dry land. Keep the carrier
// phase in world space so foam and the nearby spray break together.
fn wash_phase(xz:vec2f,t:f32,lake:f32)->f32{
 return t*mix(.294,.412,lake)+noise(xz*.038)*.81+noise(xz*.115)*.24;
}
fn shore_wash(xz:vec2f,depth:f32,dist:f32,lake:f32,grain:f32)->f32{
 let d=max(0.,depth)*mix(1.,1.85,lake);
 let reach=1.-smoothstep(1.5,7.6,d);
 let fine=1.-smoothstep(95.,530.,dist);
 let crest=wash_phase(xz,g.eye.w,lake)+d*.367;
 let lace=noise(xz*.38+vec2f(.21,-.32)*g.eye.w);
 let lip=abs(fract(crest+.21*(lace-.5)+.08*(grain-.5))-.5);
 let head=1.-smoothstep(.03,.15,lip);
 let back=1.-smoothstep(.09,.36,lip);
 let speckle=noise(xz*1.96+vec2f(.56,-.64)*g.eye.w);
 let streak=smoothstep(.33,.68,.43*lace+.32*grain+.25*speckle);
 let churn=(1.-smoothstep(.20,1.75,d))*(.09+.40*streak)*(.43+.57*lace);
 // Filter small crests into irregular patches instead of flickering lines.
 return sat((churn+reach*mix(.25*streak,head*(.18+.88*streak)+back*streak*.48,fine))*
     (1.-smoothstep(810.,1960.,dist))*mix(1.,.92,lake));
}
fn surface_swell(xz:vec2f)->vec3f{
 return swell(xz,g.eye.w)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));
}
@vertex fn settlement_vs(input:Survey)->Surface{return place(unpack_survey(input));}
@vertex fn land_vs(v:MeshIn)->Surface{
 let p=v.p-g.origin.xyz;
 let payload=vec4f(terrain_irradiance(v.p,v.n),grove_occlusion(v.c,v.p));
 return Surface(g.vp*vec4f(p,1.),p,v.n,payload,v.p,0.,vec2f(0.));
}
fn place(v:MeshIn)->Surface{
 var world=v.p;var normal=v.n;
 if v.part==4. && v.c.w==2. {
    // A bounded projected footprint keeps the lamps legible on approach.
    let q=v.p.xz-g.pavement[0].xy;
    let axis=select(-g.parallel_field.x,0.,q.x>-.5*g.parallel_field.x);
    let center=vec3f(g.pavement[0].x+axis+round(q.x-axis),25.535,v.p.z);
    let radius=clamp(length(center-g.eye.xyz-g.origin.xyz)*select(.00195,.00255,at_night()),1.,select(10.,4.5,at_night()));
    world+=vec3f((v.p.xy-center.xy)*(radius-1.),0.);
 }
 if v.part==88.{
    // Wind flexes the suspension. Chainage and lane are quantised so
    // every panel of a car follows one rigid lateral displacement.
    let along=dot(world.xz-vec2f(-7968.,5088.),vec2f(-.36,.9329523));
    let phase=round(along/32.)*.76;
    let sway=sin(g.eye.w*1.62+phase)*(.026+.012*g.climate.x);
    world+=vec3f(.9329523,0.,.36)*sway;
 }else if v.part==87.{
    let q=vec2f(-7936.+(v.c.w-2.5)*4.8,4905.2);
    let roll=.046*sin(g.eye.w*1.86+v.c.w*1.73);
    let a=rotate(world.xy-vec2f(q.x,738.),roll);
    let bob=.076*sin(g.eye.w*1.25+1.51*v.c.w);
    world=vec3f(a+vec2f(q.x,738.+bob),world.z);
    normal=vec3f(rotate(v.n.xy,roll),v.n.z);
 }else if v.part>=70.&&v.part<84.{
   let bits=u32(v.c.w);
   let delta=(vec2f(f32(bits&4095u),f32(bits>>12u))-2048.)/16.;
   let centre=round(v.p.xz*16.)/16.-delta;
   let reach=length(centre-g.origin.xz-g.eye.xz);
   if reach<1008.{
     let wave=surface_swell(centre)*(1.-smoothstep(690.,1008.,reach));
     let strength=select(.76,.39,v.part>=79.);
     world.y+=strength*(wave.x+dot(wave.yz,delta)*.22);
   }
 }else if v.part>9.5&&v.part<58.{
   let k=i32(v.part)-10;
   let park=k/16;let i=f32((k%16)/4);let j=f32(k%4);
   var farm=vec4f(-855.,8490.,-448.,-475.);
   if park==1{farm=vec4f(1820.,9360.,421.,453.);}
   if park==2{farm=vec4f(-2690.,5280.,457.,480.);}
   let centre=farm.xy+vec2f(i*farm.z+j*31.,j*farm.w-i*79.);
   let a=hash(v.part)*6.28+g.eye.w*(.77+.11*hash(v.part+.3));
   let pos=vec3f(rotate(v.p.xy,a),v.p.z)+vec3f(0.,128.,8.31);
   let xz=rotate(pos.xz,-.486)+centre;
   world=vec3f(xz.x,pos.y,xz.y);
   let n=vec3f(rotate(v.n.xy,a),v.n.z);let nn=rotate(n.xz,-.486);
   normal=vec3f(nn.x,n.y,nn.y);
 }else if v.part==6.{
   world.y+=surface_swell(round(v.p.xz/10.)*10.).x*.5;
 }
 let payload=v.c;
 let p=world-g.origin.xyz;
 // Preserve small derivatives on building faces even when a sightseeing
 // camera is several kilometres from the aircraft and world origin.
 let local=select(world,p-g.eye.xyz,v.part==3.5);
 // Twilight and night: no baked or traced solar occlusion on water and rock.
 var ridge=0.;
 if !no_direct_sun() {
    if v.part==7. {
       if v.c.w<=-1. {ridge=-1.-v.c.w;}
       else {ridge=water_shadow(world);}
    }
    else if v.part==86. || v.part==89. {ridge=ridge_eclipse(world);}
 }
 return Surface(g.vp*vec4f(p,1.),p,normal,payload,local,v.part,vec2f(ridge,0.));
}
// Identical footprint to sky_world::pavement. Keep threshold numerals clear.
fn runway(c:vec3f,q:vec2f,grit:f32,dist:f32,fp:f32)->vec3f{
 let cs=g.parallel_field;
 let field=g.pavement[0];let taxi=g.pavement[1];let crossway=g.pavement[2];
 let p=vec2f(min(abs(q.x),abs(q.x+cs.x)),abs(q.y));
 if p.x>550.||p.y>2180.{return c;}
 let inner=abs(q.x+.5*cs.x)<.5*cs.x;
 let dz=min(min(min(abs(p.y-crossway.x),abs(p.y-crossway.y)),p.y),min(abs(p.y-cs.y),abs(p.y-cs.z)));
 let dx=abs(p.x-taxi.x);
 let link=inner||abs(p.y-crossway.x)<cs.w||abs(p.y-crossway.y)<cs.w||(q.x< -cs.x&&abs(p.y-cs.z)<cs.w);
 let side=min(dx,max(p.x-field.z+taxi.y,0.));
 let fillet=length(max(vec2f(0.),cs.ww-vec2f(side,dz)));
 let diagonal=abs(p.y-920.-1.75*(p.x-field.z))*.49614;
 let endCap=length(max(vec2f(0.),vec2f(p.x-taxi.x,p.y-cs.y)))<taxi.y;
 let taxiway=p.x<=cs.x*.5&&p.y<=cs.y+taxi.y&&((dx<taxi.y&&endCap)||((p.x<=taxi.x||link)&&fillet>cs.w-taxi.y)||(p.x<taxi.x&&diagonal<taxi.y));
 if !taxiway && (p.x>=field.z||p.y>=field.w){
   // Reserve turf exclusively for the strips inside the taxi network.
   if p.y<cs.y && p.x>field.z && p.x<taxi.x {
      return vec3f(.089,.108,.046)*(.8+.042*sin(q.x*.32)+.16*noise(q*.028)+.1*grit);
   }
   let u=q.x+150.;
   let rim=select(572.-clamp((p.y-1220.)*.82,0.,185.),573.-clamp((p.y-1335.)*1.2,0.,208.),u>0.);
   let bank=min(min(rim-abs(u),1792.-p.y),(2050.-abs(u)-p.y)*.7071);
   let cell=vec2f(7.,9.);
   let uv=q/cell;
   let seam=abs(fract(uv+.5)-.5)*cell;
   let joint=curb_line(min(seam.x,seam.y),.044,fp);
   let weather=.775+.14*noise(floor(uv))+.19*grit+.095*noise(q*.037);
   let slab=vec3f(.341,.328,.302)*(weather-.19*joint);
   let asphalt=vec3f(.104,.117,.127)*weather;
   let edge=vec3f(.159,.154,.142)*(.56+.58*noise(floor(q*vec2f(.37,.46)))+.21*grit);
   if bank<2. {return mix(edge,slab,curb_line(bank,.86,fp));}
   let service=abs(bank-18.);
   let parallelRoad=abs(abs(u)-337.);
   let lane=min(service,select(1000.,parallelRoad,p.y<1460.));
   let grid=abs(fract((q.y+29.)/145.+.5)-.5)*145.;
   let linkRoad=select(100.,grid,abs(u)>337.&&p.y<1450.);
   let road=min(lane,linkRoad);
   let white=curb_line(road-5.45,.22,fp);
   let dash=curb_line(road,.23,fp)*select(0.,1.,fract((q.x+q.y)/10.)<.54);
   let servicePaint=mix(asphalt,vec3f(.78,.756,.655),max(white,dash));
   let gate=curb_line(dz,.36,fp)*select(0.,1.,link&&p.x<193.);
   let pad=mix(slab,vec3f(.88,.49,.06),gate);
   let strip=mix(pad,slab*.64,smoothstep(310.,319.,abs(u)));
   let endZone=select(0.,1.,p.y>1620.&&p.x<47.);
   let chevron=curb_line(abs(fract((p.y-.52*p.x)/29.)-.5)*29.,.75,fp);
   let blast=mix(asphalt,vec3f(.87,.55,.07),chevron);
   return mix(servicePaint,mix(strip,blast,endZone),smoothstep(6.,6.9,road));
 }
 // Joint cuts, aggregate and rubber are band limited to one pixel.
 let near=1.-smoothstep(.18,1.35,fp);
 let slabs=vec2f(q.x/5.4,(q.y+7.)/9.);
 let stitch=abs(fract(slabs+.5)-.5)*vec2f(5.4,9.);
 let aa=max(.012,fp*.48);
 let gap=1.-smoothstep(.015,.027+aa,min(stitch.x,stitch.y));
 let wear=noise(floor(slabs)+vec2f(42.,136.));
 let grit2=noise(q*21.);
 let grain=mix(.5,grit2,1.-smoothstep(.024,.092,fp));
 let aggregate=.926+.085*wear+.036*noise(q*.177);
 var asphalt=vec3f(.154,.16,.166)*aggregate*(1.-gap*.317*near);
 asphalt*=.76+.29*grit+.19*grain;
 let crack=noise(vec2f(q.x*.54+noise(q*.455),q.y*.014));
 asphalt*=1.-.17*near*smoothstep(.696,.82,crack);
 var color=c;
 if p.x<field.z&&p.y<field.w {
   color=asphalt;
   if p.x>41.||p.y>1580.{color*=1.28;}
   let lane=fract((q.y+5.)/47.)<.57&&p.y<1474.;
   let bars=p.y>1550.&&p.y<1599.&&p.x<37.&&fract(p.x*.19)>.29;
   let mark=p.y>1230.&&p.y<1283.&&abs(p.x-18.)<4.;
   let shortmark=abs(p.x-22.)<4.&&abs(p.y-1410.)<9.;
   let wheels=exp(-.17*sq(p.x-3.7))*(1.-smoothstep(0.,600.,abs(p.y-970.)));
   let track=abs(p.x-3.61+noise(q*.02)*.59);
   let rubber=1.-smoothstep(.18,.5+aa,track);
   let line=1.-smoothstep(.018,.034+aa,abs(track-.43));
   let strip=noise(vec2f(p.x*14.,q.y*.15));
   color*=1.-.3*wheels-(.095+.22*wheels)*(rubber+.74*line)*(.42+strip)*near;
   let centerlight=length(vec2f(p.x-.98,abs(fract(q.y/15.)-.5)*15.));
   color=mix(color,vec3f(.88,.805,.533),near*(1.-smoothstep(.062,.13+aa,centerlight)));
   // Lead-off arcs tangent to the runway and the perpendicular links.
   let lead=abs(length(vec2f(47.-p.x,47.-dz))-47.);
   let fastLead=abs(p.y-920.-1.75*(p.x-field.z))*.49614;
   if p.x>2. {color=mix(color,vec3f(.91,.56,.063),curb_line(fastLead,.28,fp));}
   if dz<47. && p.x>1. && p.y<cs.y {
     color=mix(color,vec3f(.91,.56,.063),curb_line(lead,.28,fp));
   }
   let threshold=abs(p.y-1601.)<1.55 && p.x<38.;
   // Read from either approach, east is 18L / 36R.
   let rx=select(q.x+cs.x,q.x,q.x> -.5*cs.x)*sign(q.y);
   let left=(q.x> -.5*cs.x)!=(q.y>0.);
   let dy=1510.-p.y;
   var ident=0.;
   if abs(dy)<32.&&p.x<22.{
     let tens=select(1u,3u,q.y>0.);
     let ones=select(8u,6u,q.y>0.);
     ident=max(digit(vec2f((rx+8.)/18.,dy/22.),tens),digit(vec2f((rx-8.)/18.,dy/22.),ones));
     let letter=vec2f(rx,dy-23.);
     let l=(abs(letter.x+4.)<1.4&&abs(letter.y)<7.)||(abs(letter.y+6.)<1.35&&abs(letter.x)<5.);
     let r=(abs(letter.x+4.)<1.4&&abs(letter.y)<7.)||(abs(letter.x)<5.&&(abs(letter.y)<1.1||abs(letter.y-6.)<1.1))||(abs(letter.x-4.)<1.35&&letter.y>0.&&letter.y<6.)||(letter.y<0.&&letter.y> -7.&&abs(letter.x+.7*letter.y)<1.6);
     if select(r,l,left){ident=1.;}
   }
   let bars_aa=select(select(0.,1.,bars),.67,fp>3.2&&p.y>1550.&&p.y<1599.&&p.x<37.);
   let edge=max(curb_line(p.x-38.,.71,fp),select(0.,curb_line(p.x,.84,fp),lane));
   color=mix(color,vec3f(.94,.912,.842),.94*max(max(edge,ident),max(bars_aa,select(0.,1.,threshold||mark||shortmark))));
 }else{
    color=vec3f(.345,.323,.289)*aggregate*(.79+.26*grit+.14*grain-.21*gap*near);
    let curve=select(100.,abs(length(cs.ww-vec2f(dx,dz))-cs.w),dx<=cs.w&&dz<=cs.w&&(p.x<taxi.x||link)&&p.y<cs.y);
    let through=select(100.,dz,p.x<=taxi.x||link);
    let fast=select(100.,diagonal,p.x<=taxi.x);
    let center=min(min(through,fast),min(curve,dx));
    let stop=abs(p.x-73.)<2.2&&dz<14.&&fract(p.x*.61)>.51;
    let stripe=curb_line(center,.35,fp);
    color*=.8+.2*smoothstep(.4,5.,center);
    color=mix(color,vec3f(.89,.754,.51),curb_line(dx-15.,.19,fp)*smoothstep(29.,36.,dz)*smoothstep(18.,23.,fast));
    color=mix(color,vec3f(.98,.566,.026),max(stripe,select(0.,1.,stop)));
 }
 return color;
}
// Solid ground and structures never use discard. Only the reflection
// pass clips underwater surfaces. Only tree cards need alpha testing.
@fragment fn mirror_land_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. || (g.optics.x>.5 && s.part>=91.) {discard;}
    return landscape(s);
}
@fragment fn land_fs(s:Surface)->@location(0) vec4f{return landscape(s);}
// Use the mesh material ids so roofs and opaque masonry stay dark.
// Occupancy is stable under camera motion. Each suite shares a lamp colour.
// A separate integer hash thins occupied rooms without changing their
// lamp colour or intensity. No frame counter or screen coordinates.
fn occupied_room(cell:vec2f,group:vec2f)->bool {
 let id=bitcast<vec2u>(vec2i(cell));
 let block=bitcast<vec2u>(vec2i(group));
 var seed=(id.x*0x9e3779b9u)^(id.y*0x85ebca6bu)^(block.x*0xc2b2ae35u)^(block.y*0x27d4eb2fu);
 seed=(seed^(seed>>16u))*0x7feb352du;
 seed=(seed^(seed>>15u))*0x846ca68bu;
 return (seed^(seed>>16u))<0x66666666u;
}
fn room_light(p:vec3f,n:vec3f,fp:f32,glass:bool,terminal:bool,ordinary:bool)->vec3f {
 let u=dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.0001)));
 let uv=vec2f(u,p.y)/vec2f(3.04,3.48);
 let group=floor(uv*vec2f(.333,1.))+floor(p.xz*.012);
 if ordinary && !occupied_room(floor(uv),group) {return vec3f(0.);}
 let suite=noise(group+1.71);
 let lamp=noise(floor(uv)+vec2f(81.,41.));
 let lit=smoothstep(.51,.76,.61*lamp+.39*suite);
 let shade=mix(vec3f(1.,.438,.129),vec3f(.55,.745,1.),smoothstep(.62,.86,suite));
 let frames=abs(fract(uv)-.5);
 let aperture=select(select(vec2f(.244,.25),vec2f(.431,.362),glass),vec2f(.32,.246),terminal);
 let aa=clamp(.16*fp,.01,.45);
 let edge=1.-smoothstep(aperture-aa,aperture+aa,frames);
 let mask=mix(edge.x*edge.y,4.*aperture.x*aperture.y,smoothstep(.82,3.9,fp));
 let power=select(lit*mix(1.88,.63,smoothstep(.71,3.4,fp)),.116+.40*lamp,terminal);
 return shade*power*mask*(1.-.56*sat(fp*.19));
}
fn field_light(q:vec2f,fp:f32)->vec3f {
 let z=abs(q.y);
 let x=min(abs(q.x),abs(q.x+g.parallel_field.x));
 let pitch=abs(fract(q.y/30.+.5)-.5)*30.;
 let r=clamp(fp*.52,.60,4.1);
 let d=vec3f(x,x-g.pavement[0].z+2.,x-g.pavement[1].x+g.pavement[1].y-.5);
 let dots=exp2(-(d*d+pitch*pitch)/(r*r))*min(1.24,.84/r);
 let end=exp2(-sq((z-1601.)/r))*select(0.,.64,x<46.);
 let runway=dots.x*.56+dots.y;
 var c=mix(vec3f(.87,.91,1.),vec3f(1.,.44,.085),smoothstep(1100.,1510.,z))*runway;
 c+=vec3f(.022,.235,1.)*dots.z+vec3f(.047,1.,.55)*end;
 let apron=smoothstep(162.,238.,x)*(1.-smoothstep(380.,540.,x));
 return (c+vec3f(.007,.004,.0018)*apron)*(1.-smoothstep(1620.,1650.,z));
}
fn night_scene(s:Surface,p:vec3f,n:vec3f,fp:f32)->vec3f{
 let k=round(s.paint.w);
 let up=sat(n.y);
 let q=p.xz-g.pavement[0].xy;
 let airport=abs(q.x+150.)<584. && abs(q.y)<1792.;
 let ambient=vec3f(.022,.046,.104)*(.54+.46*up);
 let city=city_halo(p.xz);
 let warm=vec3f(.137,.057,.014)*city;
 var c=s.paint.rgb;
 if s.part<.5{
   if p.y>SNOW_START {return night_rock(p,n,normalize(g.eye.xyz-s.p));}
   let ground=ridge_color(p,n);
   if airport && p.y>20. {return runway(ground,q,.5,0.,fp)*ambient*.60+field_light(q,fp);}
   return city_floor(ground,p,fp)*(ambient+warm*.25);
 }
 if s.part==3.5 && k==51. {return vec3f(.004,.103,.139)*(.88+.44*noise(p.xz*.53+g.eye.w*.28));}
 if s.part==3.5 && k==52. {return vec3f(.132,.44,.53)*(.75+.58*noise(p.xz+p.y-g.eye.w*3.));}
 if s.part==4. && k==2. {
    let end=abs(q.y)-g.pavement[0].w;
    let chase=fract(g.eye.w*1.7+end/420.);
    let flash=select(0.,1.-smoothstep(.045,.16,abs(chase-.5)),end>450.);
    let incoming=smoothstep(0.,.4,normalize(g.eye.xyz-s.p).z*sign(q.y));
    return c*(.038+incoming*(.96+3.5*flash));
 }
 if s.part==4. || (s.part==3.5 && k==47.) || (s.part>=90. && k==4.) {return select(4.6,1.12,airport)*c;}
 if s.part==7. || (s.part==3.5 && k==31.) {
   let eye=normalize(g.eye.xyz-s.p);
   let ripple=gradient((p.xz+marine_drift()*.06)/470.)*.048;
   let normal=normalize(select(-n,n,n.y>=0.)+vec3f(ripple.x,0.,ripple.y));
   let ray=reflect(-eye,normal);
   let nv=sat(dot(eye,normal));
   let moon=moon_water(ray,nv);
   let range=length(s.p-g.eye.xyz);
   // Keep the far water and the mirror pass cheap. Near banks reuse the
   // actual building volumes, window occupancy and street-lamp grid.
   if g.optics.x<.5 || g.origin.w>.5 || range>=2200. || ray.y<=0. {return moon;}
   let strength=(.14+.68*pow(1.-nv,3.))*(1.-smoothstep(1200.,2200.,range));
   let hit=city_ray(p+vec3f(0.,.05,0.),ray,850.);
   if hit.d>=850. {return moon+street_lux(p,normal)*strength*.23;}
   let q=p+ray*hit.d;
   let lit=room_light(q,hit.face,max(fp,hit.d*.002),false,false,true);
   let glow=street_lux(q,hit.face)+lit*select(0.,.68,hit.color.w>=0. && abs(hit.face.y)<.5);
   return mix(moon,moon*.28+glow,strength*(1.-smoothstep(550.,850.,hit.d)));
 }
 if s.part==3.5 {
   if k>=24. && k<=28. {
     let avenue=k==24. || (k==27. && c.z>=4.5) || (k==28. && c.z>14.5);
     let riverwalk=k==27. && abs(c.z-8.5)<.01;
     let pitch=select(select(93.,31.,avenue),62.,riverwalk);
     let dx=abs(fract(s.paint.x/pitch+select(.5,0.,riverwalk))-.5)*pitch;
     let dy=select(abs(s.paint.y)-s.paint.z*.43,s.paint.y+3.39,riverwalk);
     let pool=exp2(-.023*(dx*dx+dy*dy));
     let pavement=district_road(k,c,p,fp);
     return pavement*ambient*.3+street_lux(p,n)*.63+vec3f(.94,.387,.104)*(.003+.046*pool)*(.68+min(c.z,18.)*.021);
   }
   if airport && (k==48. || k==46.) {
     let bay=noise(p.xz*.058);
     return c*ambient*.54+vec3f(.019,.009,.003)*bay*bay;
   }
 }
 // Night-only receivers. The court lattice is the same one used to
 // place the four 8 m luminaires per cell in sports150.tennis.
 if s.part==3.5 && k>=61. && k<=65. {
    if k==63. {return vec3f(.36,.208,.102)+.08*c;}
    if k==64. {
       let edge=abs(p.x-1917.);
       let aisle=exp2(-.004*sq(edge-24.))*(1.-smoothstep(-2040.,-2010.,p.z));
       return c*(vec3f(.021,.037,.071)*(.5+.7*up)+vec3f(.14,.078,.032)*aisle);
    }
    if k==62. || k==65. {
       let q0=p.xz-vec2f(1625.,-3720.);
       let row=clamp(round((q0.y*29.-4.4*q0.x)/1364.8),0.,3.);
       let col=clamp(round((q0.x+7.*row)/29.),0.,1.);
       let local=q0-vec2f(29.*col-7.*row,46.*row+4.4*col);
       let d=abs(vec2f(dot(local,vec2f(.988,.1544)),dot(local,vec2f(-.1544,.988))));
       let spill=exp2(-.008*sq(d.x-6.)-.007*sq(d.y-9.));
       let edge=1.-smoothstep(16.,28.,max(d.x,d.y));
       let lux=vec3f(.36,.391,.416)*(.10+.9*spill)*edge;
       return c*(lux+ambient*.12)+lamp_irradiance(p,n,false)*c;
    }
    // The grazing beams are strongest on the cornice, then fall off on
    // the upper rings of the drum. Keep the copper ribs in shadow.
    let theta=atan2(p.x-1484.,p.z+2975.);
    let graze=(.12+.16*(1.-up)+.19*sq(sin(theta*12.)))
              *(1.-.83*smoothstep(52.,83.,p.y));
    return c*graze*vec3f(1.,.812,.60);
 }
 let glass=s.part==3.5 && (k==32. || k==37. || k==49. || k==59.);
 let block=s.part==3.5 && ((k>=1. && k<=5.) || (k>=54. && k<=58.));
 let terminal=s.part==8. && airport;
 var lit=ambient+warm*(.5+.42*(1.-up))*(1.-smoothstep(45.,209.,p.y));
 if airport {
    // Separate cool skylight from low, warm downlights at the gate stands.
    // The roof and tank tops are above the luminaires.
    // Stand floodlights follow the finite GATES and BAYS rows in fleet.rs.
    let east=q.x>0.;
    let row=select(5517.,select(4910.,7040.,p.z>6200.),east);
    let last=select(4.,5.,east && p.z>6200.);
    let dz=p.z-(row+64.*clamp(round((p.z-row)/64.),0.,last));
    let dx=p.x-select(602.,1357.,east);
    let pool=exp2(-.0016*dx*dx-.0031*dz*dz)*(1.-smoothstep(2.,10.,p.y-24.));
    lit=ambient*.64+vec3f(.017,.012,.007)+vec3f(.127,.076,.033)*pool;
 }
 if !airport && (s.part==3.5 || s.part==1.) {
   let wall=abs(n.y)<.7 && !glass;
   let masonry=wall && (block || s.part==1. || (k>=38. && k<=41.));
   lit=vec3f(.0004,.00066,.0011)+lamp_irradiance(p,n,masonry)*select(1.,1.78,wall);
 }
 if abs(n.y)<.67 && (glass||block||terminal||s.part==1.) {
    if s.part==3.5 && k>=54. && k<=59. {
       return kovik_rooms(k,p,n,fp)+c*(.64*lit+.14*ambient);
    }
    let ordinary=s.part==1. || (s.part==3.5 && (k==49. || s.paint.w-k>.125));
    return room_light(p,n,fp,glass||terminal,terminal,ordinary)*select(1.,.39,airport)+c*lit*.64;
 }
 return c*lit*(1.-.32*s.occlusion.y);
}
fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);let dist=length(s.p-g.eye.xyz);
 // Two-sided survey faces have a stable tangent for the window grid.
 if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}
 let footprint=max(.01,length(fwidth(s.local)));
 let base=s.part<.5;
 if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}
 let runway_q=p.xz-g.pavement[0].xy;
 let airport=abs(runway_q.x+150.)<710.&&abs(runway_q.y)<2210.;
 if base&&dist>=5180.&&!airport{return hills(s);}
 // Twilight: no solar shadow rays or shadow maps. Every receiver takes the
 // uniform umbra state (vis 0), so sky fill, contact darkening and
 // reflections remain while the direct and cast-shadow terms vanish.
 let nosun=no_direct_sun();
 var vis=0.;
 if !nosun {
    vis=flight_sun(s.p)*crown_sun(p,dist);
    if base || s.part==1. || s.part==7. || s.part==86. || s.part==89. || s.part==90. || s.part==3. {vis*=detail_sun(p,dist);}
    if g.optics.x<.5 {
       vis*=district_shadow(s.p);
    }else if g.origin.w<.5 {
       vis*=town_sun(p,dist);
    }
    if s.part==7. || s.part==86. || s.part==89. {vis*=1.-.97*s.occlusion.x;}
    if architectural_surface(s.part) && vis>.04 && dot(n,g.sun.xyz)>.0 {
      vis*=1.-.97*ridge_eclipse(p);
    }
 }
 var c=s.paint.rgb;
 let shade=fbm(p.xz*.00073);
 let light=select((.9+.1*shade)*sun_visibility(p),1.,nosun);
 if s.part==7.{
    let a=packet(p.xz,g.eye.w,vec4f(.106,.069,.043,.026),vec4f(.198,.276,.236,.406),vec4f(-.144,-.118,-.279,.082),vec4f(3.24,1.36,4.91,.77));
    let flow=sat(s.paint.x);
    let rapid=flow*smoothstep(.06,.42,s.paint.y);
    // Integrate noise over two alternating bounded phases. A single
    // displacement proportional to absolute time stretches at river bends.
    let current=vec2f(cos(s.paint.z),sin(s.paint.z))*(2.4+5.8*rapid)*flow;
    let phase=fract(g.eye.w*.24);
    let advect=current*(phase-.5)*4.16667;
    let next=current*(fract(phase+.5)-.5)*4.16667;
    let weight=abs(phase*2.-1.);
    let stream=mix(noise((p.xz-advect)*.115),noise((p.xz-next)*.115),weight);
    let micro=gradient((p.xz+vec2f(-.31,.24)*g.eye.w)/298.)*.14+
              gradient((rotate(p.xz,1.6)+vec2f(.27,-.11)*g.eye.w)/95.)*.052;
    let ripples=(micro*mix(.44,1.,flow)+current*(stream-.5)*.055)*(1.-smoothstep(95.,675.,dist));
    let wind=select(1.,mix(1.62,1.,flow),period_has(PERIOD_STRONG_WAVES));
    let jitter=select(1.,(.52+.64*stream)*(1.-.80*smoothstep(300.,1800.,dist)),period_has(PERIOD_STRONG_WAVES));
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
    let fill=mix(vec3f(1.),vec3f(.61,.48,.63),twilight());
    let floor=mix(scatter,bottom,transmission)*select(fill,vec3f(.70,.34,.62),period_has(PERIOD_LIT_WATER));
    let braid=mix(noise(p.xz*.087+.08*vec2f(a.y,a.z)),stream,flow);
    let riffles=rapid*mix(noise((p.xz-advect)*vec2f(.31,.135)),noise((p.xz-next)*vec2f(.31,.135)),weight)*smoothstep(.38,.74,braid);
    let whitewater=smoothstep(.55,.81,stream)*(.48+.52*noise(p.xz*.54+vec2f(a.x)));
    var foam=max((1.-smoothstep(.16,.91,depth))*smoothstep(.46,.81,braid)*(.34+.23*sin(a.x*4.+g.eye.w)),
                 riffles*whitewater*(.2+.56*(1.-smoothstep(1.,7.,depth))));
    let grazing=1.-nv;
    let fresnel=(.046+.83*pow(grazing,4.))*(1.-.58*rapid);
    var froth_color=vec3f(.62,.75,.76);
    if period_has(PERIOD_LIT_WATER) {froth_color=vec3f(.50,.36,.51);}
    if period_has(PERIOD_COAST_SPRAY) && flow<.95 && depth<4.2 && dist<1960. {
       foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
    }
    // Reflected sky and scene keep full strength without a solar umbra.
    let exposure=select(select(mix(.65,1.,sat(light*vis)),water_light(light*vis),period_has(PERIOD_LIT_WATER)),1.,nosun);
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
    let rim=pow(sat(dot(mirror_ray,g.sun.xyz)),465.)*.93*select(1.,smoothstep(.04,.45,vis),period_has(PERIOD_LIT_WATER));
    var surface=mix(lake+rim*sunColor()*light*vis,froth_color*shade_lake,foam);
    if s.paint.w>.5 {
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
    }
    if sunset() && s.paint.w>.5 {surface*=vec3f(1.03,.67,.84);}
    return tonemap(fog(surface,s.p));
 }else if s.part<.5 {
   // Within the solid runway the final colour is independent of the
   // underlying geology. Match the full shader's light and fine grit.
   if (all(abs(runway_q)<g.pavement[0].zw)) {
      c=runway(vec3f(0.),runway_q,noise(p.xz*.84),dist,footprint);
      if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}
      vis*=1.-.97*s.paint.w;
      return tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p));
   }
   var exposed=1.;
   let v=fbm((p.xz+vec2f(p.y*.21,p.y*.14))*.026);let rock=smoothstep(.196,.517,1.-n.y+.16*v);
   let coarse=fbm(p.xz*.0031);
   let fields=mix(vec3f(.067,.133,.047),vec3f(.36,.32,.137),coarse*coarse);
   c=mix(fields,vec3f(.013,.066,.042),smoothstep(.46,.66,v*.41+coarse*.59));
   c=mix(c,vec3f(.148,.136,.115)*(.53+v*.97),rock);

   c=mix(vec3f(.61,.467,.261)*(.79+.26*v),c,smoothstep(.55,5.8,p.y+2.*coarse));
   let rock_detail=fbm(vec2f(p.x*.031+p.z*.026,p.y*.064+sin(p.z*.004)*.66));
   let cliff=fbm(vec2f((p.z+p.x*.67)*.018,p.y*.009+coarse));
   let strata=fbm(vec2f((p.x-p.z)*.02,(p.y+p.x*.037+p.z*.17)*.151));
   c*=.4+v*.45+rock_detail*.27;
   c*=mix(1.,.49+cliff*.52+strata*.44,rock);
   let grove=(1.-smoothstep(.31,.58,1.-n.y))*smoothstep(15.,100.,p.y)*(1.-smoothstep(760.,1190.,p.y));
   c=mix(c,vec3f(.013,.067,.034)*(.48+noise(p.xz*.25)*.91),grove*smoothstep(.32,.65,coarse));
   let gulley=fbm(vec2f((p.x*.75-p.z)*.0065+coarse*.82,(p.y+p.z*.26)*.019));
   let canopy=noise(p.xz*.134+coarse)+.39*noise(p.xz*.284);
   let local=mix(1.,.32+.99*canopy,grove);
   c*=local*(.75+.43*gulley)*(.88+.22*cliff);
   let outcrop=crags(p,footprint)*(.61+.57*gulley+.35*v);
   c=mix(c,outcrop,.84*rock*(1.-smoothstep(890.,1270.,p.y-400.*rock+(v-.5)*262.)));
   c*=1.-.19*smoothstep(.42,.76,rock_detail)*rock;
   if p.y>SNOW_START {
      let snow=snowpack(p,n,v);
      c=mix(c,snow.rgb,snow.a);
      exposed=1.-snow.a;
   }
   if rock*exposed>.001 {
      n=normalize(mix(n,rock_face(p,n,footprint),rock*exposed));
   }
   vis*=1.-.97*s.paint.w;
   c*=1.-.2*s.paint.w;
   // Shore dunes, crushed rock, dark wet sand and cultivated meadows.
   let salt=noise(p.xz*.72);
   let ridgelet=noise(p.xz*.121);
   let wetline=p.y+.54*salt+.71*ridgelet;
   if p.y>690.&&p.y<1292. {
     let west=(p.x+6800.)*(p.x+6800.)+(p.z-4340.)*(p.z-4340.)<8317440.;
     let east=(p.x-8920.)*(p.x-8920.)+(p.z+7930.)*(p.z+7930.)<7182400.;
     if west||east{
       let h=p.y-select(1264.,738.,west);
       let rim=smoothstep(-1.,.3,h)*(1.-smoothstep(.75,6.8,h+ridgelet*2.))*.88;
       let gravel=mix(vec3f(.14,.127,.095),vec3f(.32,.285,.216),salt);
       c=mix(c,gravel*(.55+.45*smoothstep(.2,2.1,h)),rim);
     }
   }
   let tide=(1.-smoothstep(1.,2.48,wetline))*smoothstep(-2.5,.0,p.y);
   c*=1.-tide*.47;
   if p.y<5.9&&dist<740. {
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
   // World-locked turf, aggregate and exposed soil on the survey.
   let flats=smoothstep(.68,.95,n.y)*smoothstep(2.,8.,p.y)*(1.-smoothstep(670.,1010.,p.y));
   let sward=rotate(p.xz,.417);
   let rake=noise(sward*vec2f(.064,.48)+gulley);
   let straw=noise(sward*.109+ridgelet*.24);
   let mulch=noise(sward*vec2f(.61,1.31));
   let fieldWear=smoothstep(.43,.8,.41*coarse+.35*straw+.24*ridgelet);
   let turf=mix(vec3f(.041,.088,.034),vec3f(.252,.20,.091),fieldWear);
   c=mix(c,turf,.42*flats*(1.-.72*grove));
   c*=1.+flats*(.34*(straw-.5)+.23*(rake-.5)*(1.-smoothstep(.6,2.2,footprint))
                 +.24*(mulch-.5)*(1.-smoothstep(.18,.8,footprint)));
   let yard=street_contact(p,dist);
   c=neighbourhood(c,p,footprint,n);
   let lotMask=smoothstep(.87,.98,n.y)*smoothstep(1.3,3.5,p.y);
   c=mix(c,vec3f(.029,.086,.024)*(.66+.72*straw),yard.z*lotMask*.93);
   // Concrete forecourts with expansion joints anchored in world space.
   if yard.y>0. {
     let slab=p.xz/3.6;
     let joint=abs(fract(slab)-.5)*3.6;
     let cut=(1.-smoothstep(.009,.024+footprint*.45,min(joint.x,joint.y)))*(1.-smoothstep(.05,.47,footprint));
     let cement=vec3f(.272,.264,.244)*(.73+.18*noise(floor(slab+.5))+.32*mulch-.29*cut);
     c=mix(c,cement,yard.y*lotMask);
   }
   c=city_floor(c,p,footprint)*yard.x;
   c=resort_sand(c,p,n);
   c=runway(c,p.xz-g.pavement[0].xy,noise(p.xz*.84),dist,footprint);
   if dist<380.{c*=.92+noise(p.xz*3.31)*.16;}
   // Fade towards the same function as the 32 m ridge before a tile swap.
   // Do not erase the distant engineered runway during the approach.

   if dist>2170.&&!airport{
     return mix(tonemap(fog(land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb),s.p)),hills(s),smoothstep(3290.,5180.,dist));
   }

 }else if s.part>=90.{
    let env=skyBase(reflect(normalize(s.p-g.eye.xyz),n));
    if s.paint.w==4.{return tonemap(fog(c*2.5,s.p));}
    if s.paint.w==3.{c=.42*c+.61*env;}
    if s.paint.w==2.{c=mix(c,env,.29);}
    // Glancing light on the paint and a thin anodized sheen for display craft.
    let glint=reflect(normalize(s.p-g.eye.xyz),n);
    let facing=1.-abs(dot(normalize(s.p-g.eye.xyz),n));
    let coat=pow(sat(dot(glint,g.sun.xyz)),93.)*.79*vis;
    c=mix(c,env,.037+.137*facing*facing*facing)+coat*sunColor();
    c*=.965+.062*noise(p.xz*3.7);
 }else if s.part==88.{
    let v=normalize(s.p-g.eye.xyz);
    let reflected_sky=skyBase(reflect(v,n));
    if c.b>c.r+.06 {
      let tint=.24+.53*pow(sat(1.-abs(dot(v,n))),4.);
      let band=1.-smoothstep(.06,.23,abs(fract((p.x+p.z)*.72)-.5));
      c=mix(c,reflected_sky,tint)*(.77+.24*band);
    }
    else {c+=.071*reflected_sky;}
 }else if s.part==87.{
    let rim=pow(1.-sat(abs(dot(normalize(s.p-g.eye.xyz),n))),3.);
    c+=.13*rim*horizon();
 }else if s.part==86.{
    let shelf=s.paint.w;
    let fault=noise3(p*.416+vec3f(shelf*5.));
    let fissure=noise3(p*vec3f(.95,3.,1.4)+fault);
    let grain=noise3(p*5.1);
    let moss=smoothstep(.63,.98,fissure+.25*sat(n.y))*smoothstep(.67,1.7,p.y);
    let waterline=surface_swell(p.xz).x*.36+.63+.32*noise(p.xz*.71);
    let damp=1.-smoothstep(waterline-.19,waterline+.55,p.y);
    let lichen=vec3f(.203,.227,.06)*(.56+.51*grain);
    let mica=.66+.38*fault+.35*(fissure-.5)+.17*grain;
    c=mix(c*mica,lichen,moss*.49);
    let spec=pow(sat(dot(reflect(normalize(s.p-g.eye.xyz),n),g.sun.xyz)),57.);
    c=mix(c,c*.54+vec3f(.01,.026,.026)+sunColor()*.37*spec*vis,damp);
 }else if s.part==85.{
    let line=vec2f(dot(p.xz,vec2f(.487,.81)),p.y);
    let wood=1.-smoothstep(.005,.028+footprint,abs(fract(line.y*6.)-.5));
    let grain=noise(vec2f(line.x*1.45,line.y*22.));
    let dry=noise(p.xz*.33);
    c*=.76+.26*dry+.22*grain-.23*wood*(1.-smoothstep(.021,.22,footprint));
    if n.y>.87&&p.x< -7800. {
        let boards=vec2f(p.x,p.z)*vec2f(.415,4.7);
        let gaps=abs(fract(boards)-.5);
        let slat=curb_line(gaps.y,.063,footprint*4.7);
        c*=.819+.30*noise(floor(boards))-.23*slat;
    }
 }else if s.part==3.5{
    if s.paint.w==51. {
       let d=length(p.xz-vec2f(2462.,-3302.));
       let ripple=sin(d*3.1-g.eye.w*3.8+noise(p.xz*.77)*5.);
       return tonemap(fog(c*(.86+.18*ripple)+vec3f(.11)*pow(max(0.,ripple),9.),s.p));
    }
    if s.paint.w==52. {
       let drops=noise3(p*.93-vec3f(0.,4.1*g.eye.w,0.));
       return tonemap(fog(c*(.55+1.1*drops),s.p));
    }
    if s.paint.w==47. || s.paint.w==53. {return tonemap(fog(c*mix(4.2,.79,smoothstep(.24,.79,g.sun.w)),s.p));}
    if s.paint.w==49. {
       let ray=reflect(normalize(s.p-g.eye.xyz),n);
       let soft=skyBase(ray)*.092+vec3f(.008,.012,.018);
       return tonemap(fog(soft+c*(.34+.12*sat(n.y)),s.p));
    }
    let material=round(s.paint.w);
    if material>=54. && material<=60. {
       return tonemap(fog(kovik_surface(material,c,p,n,dist,footprint,light*vis),s.p));
    }
    if material==32. || material==37. || material==63.{
       return tonemap(fog(facade_glass(p,n,c,light*vis,footprint,material==37.),s.p));
    }
    if (s.paint.w>=38. && s.paint.w<=45.) || material==64. {
       let finish=wall_finish(select(s.paint.w,39.,material==64.),c,p,n,footprint);
       let stone=land_radiance(finish,p,n,dist,light*vis,s.part,c);
       return tonemap(fog(stone*(1.-.18*s.occlusion.y),s.p));
    }
    // Facade metals and shadow-box liners have no masonry joints.
    if s.paint.w==33. || s.paint.w==34. || s.paint.w==35. {
       let metal=s.paint.w==33.;
       let view=normalize(s.p-g.eye.xyz);
       let ray=reflect(view,n);
       let facing=sat(abs(dot(view,n)));
       let glint=pow(sat(dot(ray,g.sun.xyz)),68.)*sat(dot(n,g.sun.xyz));
       let rim=.046+.34*pow(1.-facing,4.);
       var finish=land_radiance(c,p,n,dist,light*vis,s.part,c);
       if metal {
          finish+=mix(vec3f(.076,.066,.054),vec3f(.38,.46,.52),sat(ray.y+.28))*rim*g.sun.w;
          finish+=sunColor()*glint*light*vis*.44;
       }else if s.paint.w==35. {
          finish*=.71+.48*noise(p.xz*2.4+vec2f(p.y*1.8));
       }else{
          finish*=.78;
       }
       return tonemap(fog(finish,s.p));
    }
    c=district_paving(s.paint,p,footprint,n,light*vis);
    if (s.paint.w>=24. && s.paint.w<=28.) || s.paint.w==46. || s.paint.w==48. { c*=street_contact(p,dist).x; }
    if ((material>=1. && material<=5. && abs(n.y)<.58) || s.paint.w==31.) {
       return tonemap(fog(c,s.p));
    }
 }else if s.part<1.5&&n.y<.7{
   // Filter the facade by pixel footprint. Subpixel panes converge to
   // a stable mean glass coverage instead of switching off in the distance.
   let k=s.paint.w;
   let uv=vec2f(dot(p.xz,normalize(vec2f(n.z,-n.x)+vec2f(.00001)))*(.254+.09*k),p.y*.292);
   let brick=abs(fract(uv)-.5);
   let radius=clamp(footprint*.127,.003,.35);
   let mask=1.-smoothstep(vec2f(.416,.32)-radius,vec2f(.416,.32)+radius,brick);
   let blur=smoothstep(.92,4.3,footprint);
   let glazing=select(.73,.39,k>.69);
   let window=mix(mask.x*mask.y,glazing,blur);
   let view=normalize(s.p-g.eye.xyz);
   let paneRay=reflect(view,n);
   let reflectedSky=city_reflection(p,n,paneRay,footprint,window_sky(paneRay,light*vis*sat(dot(n,g.sun.xyz))));
   let paneColor=vec3f(.022,.052,.079)+reflectedSky*(.086+.11*k)+.082*mix(noise(floor(uv)),.5,blur);
   let stripe=1.-smoothstep(.19,.22,abs(fract(p.y*.028+k)-.5));
   c=mix(c,paneColor,window)*(.8+.2*smoothstep(8.,62.,p.y))*(1.-.153*stripe);
   if k<.21{ c*=vec3f(1.38,.88,.71); }
 }else if s.part==1.{
   c*=slab_finish(p.xz,footprint);
   if p.z<8300.&&p.z>4200.&&abs(p.x-1010.)<506.{
      let service=noise(p.xz*.49);
      let blocks=noise(floor(p.xz*.25));
      let stains=smoothstep(.57,.84,service*.61+blocks*.39);
      let tire=length((p.xz-vec2f(1316.,6436.))*vec2f(.92,1.));
      let turn=curb_line(abs(tire-26.)-.98,.171,footprint)*(1.-smoothstep(.19,1.06,footprint));
      let apron_ao=smoothstep(6.,27.,length((p.xz-vec2f(1314.5,6425.))*vec2f(.77,1.45)));
      c*=(.938+.118*blocks-.235*stains-.175*turn)*(.76+.24*apron_ao);
   }
 }else if s.part==8.{
   let plane=vec2f(p.x+p.z,p.y);
   let pane=fract(plane*vec2f(.374,.323));
   let edge=min(abs(pane.x-.5),abs(pane.y-.5));
   let trim=(1.-smoothstep(.012,.043,edge))*(1.-smoothstep(.43,1.7,footprint));
   let reflectedSky=facade_glass(p,n,c,light*vis,footprint,false);
   // Recessed floors, bronze mullions and rooms behind the terminal glazing.
   let ray=normalize(s.p-g.eye.xyz);
   let oblique=1.-sat(abs(dot(ray,n)));
   let parallax=plane-vec2f(ray.x+ray.z,ray.y)*1.46;
   let room=floor(parallax*vec2f(.078,.233));
   let blinds=smoothstep(.27,.76,noise(room+1.7));
   let shade=fract(parallax.y*.233);
   let glass=reflectedSky;
   let inside=mix(vec3f(.022,.044,.058),vec3f(.198,.161,.12),blinds)*(.51+.47*shade);
   let lamps=smoothstep(.82,.965,shade)*(.16+.84*(1.-g.sun.w));
   c=mix(inside+vec3f(.63,.415,.179)*lamps,glass,.64+.36*oblique);
   c=mix(c,vec3f(.174,.219,.241),trim);
   return tonemap(fog(c,s.p));
 }else if s.part==9.{
   let corrugation=cos((p.x+p.z)*15.6)*(1.-smoothstep(.125,.46,footprint));
   let reveal=abs(fract(p.y*.338)-.5);
   let tin=noise(vec2f((p.x+p.z)*.45,p.y*.04));
   let runoff=smoothstep(.62,.91,tin)*(.19+.18*noise(p.xz*.39));
   c*=(1.-runoff)*(.95+.076*corrugation)*(1.-.205*(1.-smoothstep(.012,.037,reveal))*(1.-smoothstep(.32,2.,footprint)));
 }else if s.part==4.{
   return tonemap(fog((1.71+.99*(1.-g.sun.w))*s.paint.rgb,s.p));
 }
 let lit=land_radiance(c,p,n,dist,light*vis,s.part,s.paint.rgb)*(1.-.18*select(s.occlusion.y,0.,base));
 return tonemap(fog(lit,s.p));
}

// One envelope for the displaced sea and every shading term derived
// from it. Horizontal range fade, then the damping over shallow beds.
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
 // Twilight and night: no solar occlusion query (Apple maps it to ridge_eclipse).
 var eclipse=0.;
 if !no_direct_sun() {eclipse=water_shadow(vec3f(xy.x,0.,xy.y));}
 return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.,vec2f(eclipse,sun_visibility(vec3f(xy.x,0.,xy.y))));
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
 // Build157: seen from above, the metre-high 35-90 m swell reads as broad
 // deep-blue and bright-cyan bands (crest scatter plus coherent sky tilt).
 // Keep its averaged tone there. Skimming views (low v.y) are unchanged,
 // and the short ripples, catspaws and shore foam are not attenuated.
 let aerial=smoothstep(.14,.42,v.y)*smoothstep(150.,430.,dist);
 // Far islands and ridges cover only a few rows in the mirror. Keep their
 // silhouettes coherent; the near water keeps the full distortion.
 let steady=1.-.55*smoothstep(1200.,5200.,dist);
 // Relative swell amplitude at this pixel, exactly as sea_vs displaced it
 // (range fade, shallow damping, strong-wave gain). 0 on the flat far sea
 // and on the beach, so the averaged tone never exceeds the real one.
 let swellAmp=swell_fade(length(s.p.xz-g.eye.xz))*swell_depth(s.paint.x)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));
 let swellSq=swellAmp*swellAmp;
 let drift=vec2f(-.737,.166)*g.eye.w;
 let broad=fbm(xz*.023);
 let w=(xz+drift+vec2f(.31,.51)*broad);
 let u=rotate(xz,.78)-drift*.85;
 var rough=vec2f(0.);var shortwave=vec2f(0.);
 if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}
 if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}
 let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));
 var distant=vec3f(0.);
 if dist>90.{distant=ocean(xz,dist);}
 let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+
    gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;
 let wind=rotate(xz,.63)*vec2f(1.,3.1)+drift;
 var catspaw=vec2f(0.);
 if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}
 let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));
 let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));
 let fetch=noise(rotate(xz,.42)*vec2f(.004,.022)+drift*.003);
 let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));
 let n=normalize(vec3f(chop.x,1.,chop.y));
 let nv=sat(dot(n,v));let r=reflect(-v,n);
 let sky=skyBase(vec3f(r.x,max(.018,r.y),r.z));
 let light=g.sun.xyz;let foamNoise=fbm(w*.52);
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
 var depth=s.paint.x;
 if period_has(PERIOD_COAST_SPRAY) && depth<26. && dist<1960. {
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
 // Twilight: no forward sun scatter, shadow rays or solar umbra pattern.
 // Body and foam take the uniform umbra; reflections keep full exposure.
 let nosun=no_direct_sun();
 let scattering=vec3f(.005,.087,.066)*crest*(.38+select(sat(dot(v,-light)),0.,nosun));
 // The setting sun also shades the reflected environment and foam.
 var vis=0.;
 if !nosun {
    vis=flight_sun(s.p)*(1.-.97*s.occlusion.x);
    if g.optics.x>.5 {vis*=town_sun(g.origin.xyz+s.p,dist);}
    else {vis*=district_shadow(s.p);}
    let water_world=g.origin.xyz+s.p;
    if depth<24. {vis*=detail_sun(water_world,dist)*crown_sun(water_world,dist);}
 }
 let direct=vis*s.occlusion.y;
 let exposure=select(select(1.,water_light(direct),period_has(PERIOD_LIT_WATER)),1.,nosun);
 let swellTone=mix(broad,.5,.55*aerial);
 var body=(absorb*(.54+.48*swellTone)+scattering*.74)*mix(vec3f(.135,.176,.24),vec3f(1.),direct);
 var whitecap=vec3f(.784,.895,.859)*mix(.23,1.,direct);
 var specular=fres;
 var mirrorTint=vec3f(.71,.84,.91);
 if period_has(PERIOD_LIT_WATER){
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
 // In RT mode the planar pass has no player aircraft. Keep its sky,
 // small boats and distant scenery only as fallback for missed rays.
 let uv=s.clip.xy/g.size.xy;
 let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));
 let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));
 var reflection=vec3f(0.);
 // No solar lobe in twilight, so the mirror is not dimmed towards the sun.
 let shine=select(sat(dot(r,light)),0.,nosun);
 // Fraction of the sun path hidden behind a mirrored island, ridge, hull or
 // building. The mirror pass writes alpha 1 for geometry and 0 for its sky
 // (clouds and haze included), so open sea in any weather keeps the glint.
 var blocked=0.;
 if g.atmosphere.w>0. {
 let mirror=textureSampleLevel(reflected,repeat_samp,lookup,0.);
 let smudge=vec2f(.0005,.0018+.0017*broad);
 let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+
      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));
 let mixed=mix(mirror,blur,.61*glint);
 reflection=mixed.rgb;
 blocked=g.atmosphere.w*sat(mixed.a);
 }
 let sunpath=glint*(.12+.88*fetch)*(.38+.62*broad);
 c+=sunColor()*direct*(1.-blocked)*select(1.,smoothstep(.04,.46,vis),period_has(PERIOD_LIT_WATER))*(pow(shine,41.)*.22*sunpath+pow(shine,210.)*.63+pow(shine,950.)*4.78+pow(shine,5500.)*14.);
 // Irregular breakers slide up the beach and leave separate islands of
 // fading foam in the trough. World-space coordinates keep the wash fixed.
 let phase=depth*.57+g.eye.w*.315+kelp*.44+.74*broad;
 let front=fract(phase);
 var lace=0.;
 if depth<4.33 {lace=noise((xz+drift*.46)*.62);}
 let foamline=1.-smoothstep(.045,.165,abs(front-.58+.134*(lace-.5)));
 let sheet=smoothstep(.12,.49,front)*(1.-smoothstep(.52,.76,front));
 let surf=(1.-smoothstep(.88,4.33,depth))*(.065+foamline*.89+sheet*.54*lace);
 let swash=shallows*smoothstep(.54,.92,sand)*smoothstep(.21,.62,foamNoise)*.22;
 let breaking=smoothstep(.88,1.55,s.local.z+.136*broad)*smoothstep(.54,.85,foamNoise)*.62;
 var foam=sat(swash+(surf+breaking*(1.-smoothstep(56.,206.,dist)))*smoothstep(.26,.66,foamNoise)*1.23);
 if period_has(PERIOD_COAST_SPRAY){
    foam=smoothstep(1.28,2.25,s.local.z+.17*broad)*smoothstep(.38,.79,foamNoise)*.55*(1.-smoothstep(150.,620.,dist));
    if depth<7.6 && dist<1960. {foam=max(foam,shore_wash(xz,depth,dist,0.,foamNoise));}
 }
 c=mix(c,whitecap,foam);
 var coverage=0.;
 if g.optics.x>.5 && dist<3900. {
    // Short waves broaden the lobe. Keep the long-wave surface slope
    // coherent across neighbouring pixels to prevent sparkling silhouettes.
    let slopeRT=mix(delta*.44+chop*.16,chop,smoothstep(62.,240.,dist));
    let rayRT=reflect(-v,normalize(vec3f(slopeRT.x,1.,slopeRT.y)));
    let hit=scene_ray(g.origin.xyz+s.p+vec3f(0.,.035,0.),rayRT,dist*.001,dist,true);
    coverage=hit.weight*(1.-smoothstep(2350.,3900.,dist));
    // Replace the sky contribution in linear radiance. Preserve the water
    // body, suppress the sun glint behind a hit and leave foam on top.
    let spec=.042+.91*pow(1.-sat(dot(v,normalize(vec3f(slopeRT.x,1.,slopeRT.y)))),3.8);
    let bounce=mix(body,hit.rgb*exposure*select(vec3f(.77,.88,.94),mirrorTint,period_has(PERIOD_LIT_WATER)),select(spec,specular,period_has(PERIOD_LIT_WATER)));
    c=mix(c,mix(bounce,whitecap,foam),coverage);
 }
 let value=tonemap(fog(c,s.p)).rgb;
 let baseReflect=select(.163,mix(.062,.19,smoothstep(.18,.84,1.-nv)),g.optics.x>.5);
 let factor=(1.-coverage)*water_reflection_visibility(s.p)*g.atmosphere.w*sat((baseReflect+.72*fres)*(1.-foam)*(1.-.75*smoothstep(.967,.999,shine)*(1.-blocked)));
 return vec4f(mix(value,reflection*mirrorTint*sqrt(exposure),factor),1.);
}
fn car_rot(q:vec4f,v:vec3f)->vec3f{
 return v+2.*cross(q.xyz,cross(q.xyz,v)+q.w*v);
}
@vertex fn traffic_vs(@location(0) xyz:vec3f,@location(1) normal:vec3f,@location(2) coat:vec4f,
 @location(3) center:vec3f,@location(4) q:vec4f,@location(5) tint:vec3f)->Surface{
 let anchor=center-g.origin.xyz;
 let scale=1.-smoothstep(1100.,1350.,distance(anchor,g.eye.xyz));
 let p=anchor+car_rot(q,xyz)*scale;
 let paint=select(coat.rgb*tint,coat.rgb,coat.a>.5);
 return Surface(g.vp*vec4f(p,1.),p,car_rot(q,normal),vec4f(paint,coat.a),xyz,0.,vec2f(0.));
}
@fragment fn traffic_fs(s:Surface)->@location(0) vec4f{
 let n=normalize(s.n);
 // Twilight: no solar shadow queries and no direct or glint term.
 var direct=0.;
 if !no_direct_sun() {
    direct=flight_sun(s.p)*crown_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));
    if g.optics.x>.5 {direct*=town_sun(g.origin.xyz+s.p,length(s.p-g.eye.xyz));}
    else {direct*=district_shadow(s.p);}
 }
 let sun=sat(dot(n,g.sun.xyz))*direct;
 let kind=s.paint.w;
 let view=normalize(s.p-g.eye.xyz);
 let ray=reflect(view,n);
 var c=s.paint.rgb*(vec3f(.34,.39,.45)+.14*n.y+sunColor()*.86*sun);
 if kind<.5||abs(kind-2.)<.5 {
   let gloss=select(.052,.29,kind>1.);
   c+=mix(vec3f(.12,.16,.21),vec3f(.51,.69,.89),sat(.45+.72*ray.y))*gloss;
   c+=sunColor()*direct*.67*pow(sat(dot(ray,g.sun.xyz)),48.);
 }
 if at_night(){
    c=s.paint.rgb*(vec3f(.003,.005,.009)+street_lux(s.p+g.origin.xyz,n));
    if kind>2.5 {
       c=select(vec3f(3.8,.013,.003),vec3f(3.6,3.15,2.28),s.local.z>0.);
    }
 }else if kind>2.5{c+=s.paint.rgb*mix(2.4,.37,g.sun.w);}
 return tonemap(fog(c,s.p));
}

// One tapered pool on the road and two pairs of small luminous lenses.
// The same body quaternion carries all five quads around bends and grades.
@vertex fn headlights_vs(@builtin(vertex_index) vid:u32,
 @location(0) center:vec3f,@location(1) q:vec4f,@location(2) tint:vec3f,@location(3) nose:f32)->Surface{
 let corner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));
 let i=vid/6u;
 let uv=corner[vid%6u];
 let anchor=center-g.origin.xyz;
 let dist=distance(anchor,g.eye.xyz);
 let front=i<3u;
 let side=select(-1.,1.,(i%2u)==0u);
 let sign_z=select(-1.,1.,front);
 let scale=1.-smoothstep(1100.,1350.,dist);
 let width=select(.73,.94,nose>2.64);
 let height=select(.65,.9,nose>2.64);
 let radius=clamp(.32+dist*.0016,.32,.66);
 var local=vec3f(side*width+uv.x*radius,height+(uv.y-.5)*radius*1.58,sign_z*(nose+.055));
 if i==0u {local=vec3f((1.25+uv.y*2.6)*uv.x,.11,nose+uv.y*16.);}
 let p=anchor+car_rot(q,local)*scale;
 let facing=dot(car_rot(q,vec3f(0.,0.,sign_z)),normalize(g.eye.xyz-anchor));
 let glow=select(vec3f(1.,.025,.008),vec3f(1.,.928,.767),front);
 return Surface(g.vp*vec4f(p,1.),p,vec3f(0.,1.,0.),vec4f(glow,scale),vec3f(uv,facing),f32(i),vec2f(dist,width));
}
@fragment fn headlights_fs(s:Surface)->@location(0) vec4f{
 let uv=s.local.xy;
 var a=0.;
 if s.part<.5 {
    let spread=.34+1.56*uv.y;
    let x=(1.25+uv.y*2.6)*abs(uv.x);
    let lobes=exp(-sq((x-s.occlusion.y)/spread));
    a=.52*lobes*(1.-smoothstep(.02,1.,uv.y))*smoothstep(0.,.08,uv.y);
    a*=1.-smoothstep(500.,950.,s.occlusion.x);
 }else{
    let d=length(vec2f(uv.x,uv.y*2.-1.));
    a=(1.-smoothstep(.41,1.,d))*smoothstep(-.02,.24,s.local.z);
 }
 return vec4f(s.paint.rgb,sat(a)*s.paint.a);
}
struct TrailIn{
 @location(0) anchor:vec4f, @location(1) track:vec4f, @location(2) flow:vec4f,
}
struct Particle{
 @builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) tint:vec4f,@location(2) brush:vec2f
}
fn corner(i:u32)->vec2f{
 let x=select(-1.,1.,i==1u||i==4u||i==5u);
 let y=select(-1.,1.,i==2u||i==3u||i==5u);
 return vec2f(x,y);
}
fn billboard(center:vec3f,uv:vec2f,sz:vec2f,angle:f32,tint:vec4f,brush:vec2f)->Particle{
 let a=g.vp*vec4f(center,1.);
 let k=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 let off=rotate(uv*sz,angle)*vec2f(g.size.y/g.size.x,1.)*k;
 return Particle(a+vec4f(off,0.,0.),uv,tint,brush);
}
// Short, staggered fans along the shoreline. Use the same depth phase as
// the advancing lip, then let each droplet follow a ballistic arc.
fn shore_spray(v:TrailIn,vid:u32)->Particle{
 let id=f32(vid/6u);
 let lake=v.flow.x;
 let axis=v.track.xy;
 let along=vec2f(-axis.y,axis.x);
 let seed=dot(v.track.zw,vec2f(.41,.37))+id*.91;
 let a=hash(seed);let b=hash(seed+4.2);let c=hash(seed+7.4);
 let k=mix(1.,.60,lake);
 let lateral=along*((a-.5)*15.);
 let pos=v.track.zw+lateral;
 let phase=wash_phase(pos,g.eye.w,lake);
 let t=fract(phase-.45-.08*b)/mix(.294,.412,lake);
 let speed=(2.8+3.2*b)*k*(.69+.31*v.flow.y);
 let foglet=id<17.;
 let y=.06+t*(speed-4.905*t)*select(1.,.55,foglet);
 let offset=lateral+axis*((t*(1.9+2.8*c)-2.8)*k)+along*((a-.5)*1.6*t);
 let p=v.anchor.xyz+vec3f(offset.x,y,offset.y);
 let range=length(p-g.eye.xyz);
 let fade=smoothstep(.0,.095,t)*(1.-smoothstep(.54,1.,t*5.2/speed))*(1.-smoothstep(44.,128.,range));
 let size=select(vec2f(.027,.056)*(.5+c),vec2f(1.53,.48)*(.86+c+t),foglet)*k;
 let alpha=fade*select(.89,.27,foglet);
 // Twilight: the baked solar exposure becomes the uniform umbra.
 let tint=mix(vec3f(.48,.39,.59),vec3f(.98,.74,.70),sat(y*.54+.21*b))*sqrt(water_light(select(v.flow.z,0.,no_direct_sun() && !at_night())));
 return billboard(p,corner(vid%6u),select(vec2f(0.),size,alpha>.001),(a-.5)*.5,vec4f(tint,alpha),vec2f(select(0.,1.,foglet),seed));
}
@vertex fn spray_vs(v:TrailIn,@builtin(vertex_index) vid:u32)->Particle{
 if v.anchor.w<0.{return shore_spray(v,vid);}
 let id=vid/6u;
 let sign_x=select(-1.,1.,id%2u==1u);
 let k=select(v.flow.x,v.flow.y,sign_x>0.);
 let j=id/2u;
 let seed=f32((u32(v.anchor.w)*73u+id*179u)%1021u);
 let a=hash(seed);let b=hash(seed+1.3);let c=hash(seed+3.7);let d=hash(seed+7.);
 let time=max(.0,g.eye.w-v.track.w);
 let u=vec2f(-v.track.y,v.track.x);
 let power=sqrt(sat(k*1.38));
 let fade=smoothstep(.0,.026,time);
 let speed=clamp(v.track.z/250.,.55,1.47);
 let age=time*(.91+.21*a);
 let phase=v.anchor.w;
 let burst=.84+.32*sin(phase*.373+sign_x*2.4)+.22*cos(phase*.807-sign_x*.5);
 let radius=1.46+2.6*burst+.89*sin(phase*2.81)+(4.+39.*power)*speed*age/(1.+age*1.56);
 let peak=pow(age,.78)*exp(-age*3.94)*power*burst;
 var height=peak*(16.+13.*a)*v.flow.w;
 var side=radius*(.67+.56*c)+.9*b+sin(11.*age+2.7*c)*peak*10.;
 var alpha=fade*k*1.26;
 var dim=vec2f(1.+age*2.5);
 var spin=a*3.;
 var detail=1.;
 if j<8u{
   // Rolling sheet, anchored to the world where the aircraft passed.
   let curve=.12+1.72*c+age*2.64;
   side=radius+.85*b+peak*16.*sin(curve);
   height=peak*24.*(1.-cos(curve))*v.flow.w+.15;
   dim=vec2f(.97+age*2.75,.67+age*3.72);
   alpha*=.58*(1.-smoothstep(.08,.46,age));
   spin=sign_x*(.8-curve);
 }else if j<29u{
   // Ballistic spray, then drag. The direction belongs to the historical tick.
   let t=age*(.8+.42*c);
   side=1.6+burst*2.28+c*2.11+t*(12.+53.*b)*power/(1.+t*1.04);
   height=(t*(6.+a*42.)*power*v.flow.w-8.5*t*t)/(1.+t*2.2);
   dim=vec2f(.017+.067*d,.031+.22*d*(1.-sat(t)));
   spin=-sign_x*(.42+1.31*b);
   alpha*=1.91*(1.-smoothstep(.22,.95,age));detail=0.;
 }else{
   // A soft, widening fine-mist volume. Do not leave a persistent centre streak.
   height=(.31+height*.83+4.41*b*age+pow(age,1.32)*(.44+.55*g.climate.x));
   side+=age*(4.*d-2.);
   dim=vec2f(1.23+age*4.85,1.2+age*3.);
   alpha*=.21*(1.-smoothstep(.065,2.35,age))*exp(-age*1.74);
 }
 let drift=v.track.xy*(c*5.6-2.8+age*(7.+5.*d))+u*(side*sign_x+v.flow.z*age*8.);
 // Wind displaces the slow mist more than the ballistic droplets.
 let sail=select(.14,.88,j>=29u);
 let breeze=vec2f(1.,-.47)*age*age*(.84+2.4*g.climate.x)*sail;
 let local=drift+breeze;
 let p=v.anchor.xyz+vec3f(local.x,height+(a-.5)*.63,local.y);
 if alpha<.001||height< -.3||age>2.44{alpha=0.;dim=vec2f(0.);}
 return billboard(p,corner(vid%6u),dim,spin,vec4f(mix(vec3f(.633,.77,.89),vec3f(.99,.933,.806),sat(height*.15))*select(1.,.073,at_night()),alpha),vec2f(detail,c*27.));
}
// Draw the front faces of two local volumes. The ray integral preserves
// the flattened silhouette at every camera angle, including directly aft.
struct Flame {
 @builtin(position) clip:vec4f,
 @location(0) q:vec3f,
 @location(1) eye:vec3f,
 @location(2) side:f32,
}
fn flame_extent()->vec3f {return vec3f(1.14,.85,.68+3.55*g.power.z);}
@vertex fn plume_vs(@builtin(vertex_index) vid:u32)->Flame{
 let side=select(-1.,1.,vid>=36u);
 let face=(vid/6u)%6u;
 let axis=face/2u;
 let sign_dir=select(-1.,1.,face%2u==1u);
 let size=flame_extent();
 let center=vec3f(0.,0.,size.z);
 let basis=mat3x3f(arcJetTurn(vec3f(1.,0.,0.),side,1.),
                   arcJetTurn(vec3f(0.,1.,0.),side,1.),
                   arcJetTurn(vec3f(0.,0.,1.),side,1.));
 let pin=arcSocket(side)+basis*vec3f(0.,0.,.60);
 let eye=transpose(basis)*((transpose(g.body)*vec4f(g.eye.xyz,0.)).xyz-pin);
 let uv=corner(vid%6u);
 var q=center;
 q[axis]+=sign_dir*size[axis];
 q[(axis+1u)%3u]+=uv.x*size[(axis+1u)%3u];
 q[(axis+2u)%3u]+=uv.y*size[(axis+2u)%3u];
 let world=g.body*vec4f(pin+basis*q,1.);
 var clip=g.vp*vec4f(world.xyz,1.);
 if (eye[axis]-center[axis])*sign_dir<=size[axis] {clip=vec4f(0.,0.,-1.,1.);}
 return Flame(clip,q,eye,side);
}
@fragment fn plume_fs(f:Flame)->@location(0) vec4f{
 let v=normalize(f.q-f.eye);
 let sz=flame_extent();
 let end=sz*sign(v)+vec3f(0.,0.,sz.z);
 let far=select(vec3f(1e4),(end-f.q)/select(vec3f(1.),v,abs(v)>vec3f(.00001)),abs(v)>vec3f(.00001));
 let segment=max(0.,min(far.x,min(far.y,far.z)));
 // Short side views cross much less volume than a view up the plume.
 let samples=i32(clamp(ceil(segment*4.),9.,24.));
 let dt=segment/f32(samples);
 let b=g.power.z;
 let time=g.eye.w;
 let phase=f.side*2.41+time*8.1;
 var color=vec3f(0.);
 for(var i=0;i<samples;i++){
    let p=f.q+v*(f32(i)+.5)*dt;
    let u=p.z/(2.*sz.z);
    let phase_z=p.z*4.3-phase;
    let bend=vec2f(sin(phase_z*.53),cos(phase_z*.77))*u*u*.115;
    let baseRadius=length(p.xy);
    if baseRadius>.99 {continue;}
    let noiseA=noise3(vec3f(p.xy*6.4,p.z*1.96-time*8.)+f.side*6.);
    let rad=(p.xy+bend)/vec2f(.65-.225*u,.197+.20*u);
    let r=mix(max(abs(rad.x),abs(rad.y)),length(rad),smoothstep(0.,.48,u));
    let pulse=.72+.28*cos(p.z*5.1+.22*sin(phase)+p.z*p.z*.32);
    let d=r+(.11+.43*u)*(noiseA-.5);
    let core=1.-smoothstep(.07,.72*pulse,d);
    let fringe=1.-smoothstep(.53,1.18,d);
    let streak=noise(vec2f(p.x*14.+p.z*.21,p.y*16.+phase*.41));
    let decay=(1.-smoothstep(.04,1.,u))*(.39+.91*noiseA)*(.59+.82*streak);
    let fire=mix(vec3f(1.,.182,.026),vec3f(.59,.18,.27),smoothstep(.09,.72,u));
    let glints=1.-smoothstep(.032,.24,abs(d-.71*pulse));
    let light=fire*(fringe*.19+.24*glints*pulse)+vec3f(1.,.72,.43)*core*pulse;
    color+=light*decay*dt;
 }
 let scale=select(.262,1.22,at_night());
 return vec4f(1.-exp(-color*b*scale),0.);
}
@fragment fn spray_fs(v:Particle)->@location(0) vec4f{
 let r=dot(v.uv,v.uv);
 if r>=1.{discard;}
 var density=(1.-r)*(1.-r);
 if v.brush.x>.5{density*=smoothstep(.29,.78,fbm(v.uv*4.+v.brush.y));}
 return vec4f(v.tint.rgb,sat(v.tint.a*density));
}
// One strip per flight tick. Adjacent edges share the same world-space phase.
struct Crest{@builtin(position) pos:vec4f,@location(0) st:vec3f,@location(1) amp:vec2f}
@vertex fn crest_vs(prev:TrailIn,@location(3) anchor:vec4f,@location(4) track:vec4f,@location(5) flow:vec4f,@builtin(vertex_index) vid:u32)->Crest{
 let uv=corner(vid%6u)*.5+.5;
 if anchor.w-prev.anchor.w!=1.{return Crest(vec4f(0.,0.,-1.,1.),vec3f(0.),vec2f(0.));}
 let v=TrailIn(select(prev.anchor,anchor,uv.y>.5),select(prev.track,track,uv.y>.5),select(prev.flow,flow,uv.y>.5));
 let sign_x=select(-1.,1.,vid>=72u);
 let force=select(v.flow.x,v.flow.y,sign_x>0.);
 let t=(f32((vid/6u)%12u)+uv.x)/12.;
 let age=g.eye.w-v.track.w;
 let ph=v.anchor.w;
 let pulse=.88+.189*sin(ph*.62+sign_x*1.4)+.096*cos(ph*1.7+sign_x);
 let K=sqrt(sat(force*1.35))*pulse;
 let lift=smoothstep(.0,.106,age)*(1.-smoothstep(.21,.63,age))*K;
 let curve=t*2.47+age*1.5;
 let r=3.4+age*30.*K+sin(ph*.41)*.47+lift*(2.08*sin(curve*1.65)+1.62*t);
 let right=vec2f(-v.track.y,v.track.x);
 let xz=v.anchor.xz+right*(sign_x*r+v.flow.z*age*9.);
 let level=ocean(xz+g.origin.xz,0.).x;
 let y=level-.3+lift*2.28*(1.-cos(curve))*v.flow.w;
 let pos=g.vp*vec4f(xz.x,v.anchor.y+y,xz.y,1.);
 return Crest(pos,vec3f(ph*.48,t,age),vec2f(lift,force));
}
@fragment fn crest_fs(v:Crest)->@location(0) vec4f{
 let n=fbm(v.st.xy*vec2f(.81,5.71));
 let t=v.st.y;
 let k=1.-smoothstep(.72,1.15,t+.38*(.48-n));
 let white=smoothstep(.1,.78,t)*(.28+.8*n);
 let sunlight=select(sat(dot(normalize(vec3f(.23,1.,t-.4)),g.sun.xyz)),0.,no_direct_sun() && !at_night());
 let thin=smoothstep(.53,.99,t);
 let backlit=mix(vec3f(.263,.418,.476),vec3f(.84,.897,.916)*sunColor(),.45+.51*sunlight);
 let c=mix(vec3f(.022,.167,.232),backlit,white)+thin*vec3f(.049,.068,.076);
 let a=v.amp.x*(.075+.59*smoothstep(.37,.75,n))*k*smoothstep(.0,.19,t);
 return vec4f(c*select(1.,.11,at_night()),a);
}

// Camera-facing red obstruction lights. Phase is shared by a building's
// corners. Lamp time is replay time so pause, seek and replay stay identical.
@vertex fn obstruction_vs(@location(0) lamp:vec4f,@builtin(vertex_index) vid:u32)->Particle{
 let centre=lamp.xyz+vec3f(0.,1.07,0.)-g.origin.xyz;
 let d=length(centre-g.eye.xyz);
 let phase=fract(g.eye.w*.72+lamp.w);
 let flash=1.-smoothstep(.055,.17,abs(phase-.5));
 let energy=select(mix(.39,.085,g.sun.w)+flash,.114+.66*flash,at_night());
 let fade=1.-smoothstep(2100.,4350.,d);
 let clip=g.vp*vec4f(centre,1.);
 let f=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 let radius=max(.54,clip.w*select(mix(15.,10.,g.sun.w),8.,at_night())/(f*g.size.y));
 return billboard(centre,corner(vid),vec2f(radius),0.,vec4f(1.,.016,.004,energy*fade),vec2f(flash,0.));
}
@fragment fn obstruction_fs(v:Particle)->@location(0) vec4f{
 let r=dot(v.uv,v.uv);
 let core=exp(-19.*r);
 let halo=exp(-5.3*r);
 let alpha=sat((1.62*core+.39*halo)*v.tint.a);
 return vec4f(v.tint.rgb+vec3f(0.,.145,.042)*core*v.brush.x,alpha);
}
// Physical panels in the eye-relative seat frame. The optical combiner
// is a separate transparent surface. No screen-space helmet overlay.
fn deck_vertex(p:vec3f,n:vec3f,paint:vec4f,part:f32)->Surface{
 let l=(g.body*vec4f(p+g.seat.xyz,0.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,paint,p,part,vec2f(0.));
}
@vertex fn deck_vs(v:MeshIn)->Surface{
 var p=v.p;
 if v.part==23. {p.z+=(g.controls.w-.5)*.062;}
 if v.part==16. {p.x+=g.controls.y*(p.y+.48)*.21;p.z+=g.controls.x*(p.y+.48)*.23;}
 if v.part==17. {p.z+=(.5-g.panel.w)*.135;}
 return deck_vertex(p,v.n,v.c,v.part);
}
fn line2(q:vec2f,start:vec2f,end:vec2f,width:f32)->f32{
 let ab=end-start;
 let closest=start+ab*sat(dot(q-start,ab)/max(.000001,dot(ab,ab)));
 return 1.-smoothstep(width*.45,width,length(q-closest));
}
fn digit(q:vec2f,n:u32)->f32{
 if any(abs(q)>vec2f(.47,.74)){return 0.;}
 let flags=array<u32,10>(63u,6u,91u,79u,102u,109u,125u,7u,127u,111u)[min(n,9u)];
 let u=abs(q);
 let horizontal=select(select(8u,1u,q.y>0.),64u,u.y<.28);
 let vertical=select(select(16u,32u,q.y>0.),select(4u,2u,q.y>0.),q.x>0.);
 let h=length(vec2f(max(0.,u.x-.21),min(u.y,abs(u.y-.565))));
 let v=length(vec2f(abs(u.x-.314),max(0.,abs(u.y-.28)-.166)));
 return 1.-smoothstep(.056,.101,min(select(1.,h,(horizontal&flags)!=0u),select(1.,v,(vertical&flags)!=0u)));
}
fn readout(q:vec2f,value:f32,count:i32)->f32{
 if abs(q.y)>.75||abs(q.x)>f32(count)*.5{return 0.;}
 let x=f32(count)*.5-q.x;
 return digit(vec2f(fract(x)*-1.+.5,q.y),u32(round(abs(value))/pow(10.,floor(x)))%10u);
}
const mint=vec3f(.055,1.,.57);
const cyan=vec3f(.108,.736,1.);
const amber=vec3f(1.,.452,.037);
// Four atlas cells, measured from the centre of the label in panel coordinates.
fn label4(p:vec2f,chars:vec4u)->f32{
 let q=vec2f(p.x/.107+2.,.5-p.y/.206);
 if q.x<0.||q.x>=4.||q.y<.03||q.y>.97{return 0.;}
 let k=chars[u32(q.x)]-32u;
 let glyph=vec2f(f32(k%16u),f32(k/16u));
 let uv=vec2f(.128+fract(q.x)*.744,q.y);
 return textureSampleLevel(letters,repeat_samp,(glyph+uv)/vec2f(16.,6.),0.).r;
}
fn signed4(p:vec2f,v:f32)->f32{
 let r=readout(p/.154,v,4);
 let local=p+vec2f(.40,0.);
 let plus=select(.0,line2(local,vec2f(0.,-.047),vec2f(0.,.047),.017),v>=0.);
 return max(r,max(plus,line2(local,vec2f(-.056,0.),vec2f(.056,0.),.017)));
}
fn display(u:vec2f,id:f32)->vec3f{
 let b=vec3f(.002,.011,.024);
 var c=b;
 let r=length(u);
 let box=max(abs(u.x),abs(u.y));
 let grid=abs(fract(u*4.+.5)-.5);
 let cross=max(line2(u,vec2f(-.25,0.),vec2f(.25,0.),.016),line2(u,vec2f(0.,.1),vec2f(0.,-.093),.024));
 let white=vec3f(.68,.87,.92);
 if id==11. {
    let map=g.origin.xz+rotate(vec2f(u.x,-u.y)*g.page.x*1000.,g.panel.z);
    let h=bed(map);
    let relief=sat(.45+(bed(map+vec2f(34.,-23.))-h)*.033);
    let slope=vec3f(.024,.129,.087)+vec3f(.158,.083,.018)*sat(h/1120.);
    c=mix(vec3f(.004,.034,.072)+vec3f(.0,.034,.038)*smoothstep(-35.,3.,h),slope*(.53+.58*relief),smoothstep(-2.,5.,h));
    c+=vec3f(.009,.032,.035)*(1.-smoothstep(.0,.039,min(grid.x,grid.y)));
    c+=vec3f(.055,.155,.073)*(1.-smoothstep(2.,23.,abs(h)));
    c+=mint*(1.-smoothstep(.001,.012,abs(r-.69)))*.37;
    c+=cyan*(1.-smoothstep(.003,.017,abs(r-.35)))*.17;
    let airfield=g.pavement[0];
    let offset=min(abs(map-airfield.xy),abs(map-airfield.xy+vec2f(g.parallel_field.x,0.)));
    c+=amber*(1.-smoothstep(58.,158.,offset.x))*(1.-smoothstep(airfield.w,airfield.w+80.,offset.y));
    c+=mint*line2(u,vec2f(.0,.15),vec2f(.0,.64),.013)*.8;
    c+=white*max(cross,line2(u,vec2f(.0,.13),vec2f(.0,-.18),.021));
    let angle=atan2(u.x,u.y+.0001)+g.panel.z;
    if r>.665 && r<.744 && abs(fract(angle*(36./(2.*PI))+.5)-.5)<.061 {c+=white*.68;}
    if abs(u.y)>.73 {c=mix(c,b,.83);}
    c+=mint*label4(u-vec2f(-.66,.842),vec4u(78u,65u,86u,32u));
    c+=white*readout((u-vec2f(.65,.839))/.133,g.panel.x,3);
    c+=white*label4(u-vec2f(-.67,-.855),vec4u(82u,78u,71u,32u));
    c+=cyan*readout((u-vec2f(.41,-.85))/.13,g.page.x,2);
    c+=cyan*label4(u-vec2f(.82,-.856),vec4u(75u,77u,32u,32u));
    c+=amber*label4((u-rotate(vec2f(.071,.55),g.panel.z))/.92,vec4u(32u,78u,32u,32u));
 } else if id==12. && g.page.y<.5 {
    let f=rotate(u,-g.flight.z);
    let v=f.y+g.flight.w*1.4;
    c=mix(vec3f(.174,.071,.023),vec3f(.014,.147,.308),smoothstep(-.011,.011,v));
    c+=white*(1.-smoothstep(.002,.016,abs(v)));
    let mark=abs(fract(v*5.9+.5)-.5);
    if abs(f.x)<.27&&abs(f.x)>.068&&mark<.06 {c+=white*.72;}
    if r>.70{ c=b+cyan*(1.-smoothstep(.004,.015,abs(r-.73)))*.44;}
    let angle=atan2(f.x,f.y+.0001);
    if r>.705&&r<.807&&abs(angle)<1.64&&abs(fract(angle*5.72958+.5)-.5)<.065 {c+=white*.76;}
    c+=amber*max(cross,line2(u,vec2f(-.039,-.042),vec2f(.039,-.042),.025));
    c+=amber*line2(f,vec2f(.0,.626),vec2f(.0,.716),.033);
    c+=white*label4(u-vec2f(-.64,.846),vec4u(72u,68u,71u,32u));
    c+=cyan*readout((u-vec2f(0.,.864))/.135,g.panel.y,3);
    c+=select(amber,mint,g.controls.w<.01||g.controls.w>.99)*label4(u-vec2f(.728,.85),select(vec4u(32u,85u,80u,32u),vec4u(32u,68u,78u,32u),g.controls.w>.5));
    let state=select(vec4u(65u,85u,84u,79u),vec4u(76u,73u,86u,69u),g.size.z>.5);
    let word=select(select(state,vec4u(80u,65u,85u,83u),g.size.w>.5),vec4u(69u,78u,68u,32u),g.size.w>1.5);
    c+=select(cyan,amber,g.size.w>.5)*label4((u-vec2f(-.674,-.842))/.94,word);
    c+=white*label4((u-vec2f(-.112,-.84))/.94,vec4u(65u,71u,76u,32u));
    c+=mint*readout((u-vec2f(.42,-.842))/.132,g.flight.y,4);
    c+=mint*label4(u-vec2f(.923,-.85),vec4u(77u,32u,32u,32u));
 } else if id==12. {
    c+=mint*label4(u-vec2f(-.60,.799),vec4u(68u,65u,84u,65u));
    c+=cyan*label4(u-vec2f(.66,.799),vec4u(65u,73u,82u,32u));
    for(var j=0;j<4;j++){
       let y=.431-.369*f32(j);
       let p=u-vec2f(-.61,y);
       let ids=array<vec4u,4>(vec4u(77u,47u,83u,32u),vec4u(86u,47u,83u,32u),vec4u(82u,79u,76u,76u),vec4u(80u,73u,84u,32u));
       let v=vec4f(g.panel.x,g.aero.w,degrees(g.flight.z),degrees(g.flight.w));
       c+=white*label4(p,ids[j]);
       c+=select(mint,cyan,j%2==0)*signed4(u-vec2f(.481,y),v[j]);
       if abs(p.y-.186)<.009&&abs(u.x)<.89 {c+=cyan*.23;}
    }
 } else if g.page.z<.5 {
    for(var i=0;i<2;i++){
       let offset=vec2f(-.46+.92*f32(i),.424);
       let p=u-offset;
       let a=(atan2(p.x,p.y+.0001)+2.45)/4.90;
       let circle=1.-smoothstep(.016,.042,abs(length(p)-.336));
       let pct=select(g.engine.x,g.engine.y,i==1);
       if a>=0.&&a<1. {
           c+=mix(vec3f(.061),select(mint,amber,a>.94),1.-step(pct*.01,a))*circle;
           if length(p)>.376&&length(p)<.426&&abs(fract(a*10.+.5)-.5)<.047 {c+=white*.67;}
       }
       c+=white*readout(p/.131,pct,3);
       c+=cyan*label4((p+vec2f(-.057,.210))/.88,select(vec4u(32u,78u,49u,32u),vec4u(32u,78u,50u,32u),i==1));
    }
    for(var j=0;j<3;j++){
       let y=-.21-.292*f32(j);
       let vals=vec3f(g.system.y,g.panel.w*100.,g.engine.z*100.);
       let fill=vec3f(sat(g.system.y/1100.),sat(g.panel.w/1.2),g.engine.z)[j];
       let ids=array<vec4u,3>(vec4u(69u,71u,84u,32u),vec4u(84u,72u,82u,32u),vec4u(70u,85u,69u,76u));
       let tint=select(select(mint,cyan,j==0),amber,(j==1&&g.panel.w>1.)||(j==2&&fill<.15));
       c+=white*label4(u-vec2f(-.67,y),ids[j]);
       c+=tint*readout((u-vec2f(.646,y))/.111,vals[j],select(3,4,j==0));
       if abs(u.y-y)<.035&&abs(u.x+.031)<.358{
          c+=select(vec3f(.044),tint,u.x+.389<fill*.716);
       }
    }
 } else {
    c+=mint*label4(u-vec2f(-.621,.79),vec4u(70u,85u,69u,76u));
    c+=white*readout((u-vec2f(.287,.79))/.14,g.system.w,4);
    c+=cyan*label4(u-vec2f(.836,.79),vec4u(75u,71u,32u,32u));
    for(var i=0;i<4;i++){
       let x=(f32(i)-1.5)*.45;
       let capacity=vec4f(1500.,1500.,2500.,2700.);
       let fill=sat(g.tanks[i]/capacity[i]);
       if abs(u.y-.133)<.4&&abs(u.x-x)<.12 {
           c+=select(vec3f(.031,.059,.086),select(amber,mint,fill>.16),u.y+.267<fill*.80);
           if abs(fract((u.y+.267)*6.25)-.5)<.049 {c*=.51;}
       }
       c+=white*readout((u-vec2f(x,-.431))/.104,fill*100.,3);
       c+=cyan*label4((u-vec2f(x+.044,-.729))/.84,array<vec4u,4>(vec4u(32u,76u,32u,32u),vec4u(32u,82u,32u,32u),vec4u(70u,87u,68u,32u),vec4u(65u,70u,84u,32u))[i]);
    }
 }
 return c+cyan*(1.-smoothstep(.004,.019,abs(box-.982)))*.28;
}
// Project incident sunlight onto the two curved canopy frames, then the
// glare shield. Work in seat metres so banking moves the penumbra over the
// panels, independent of head tracking or which eye is being shaded.
fn deck_light(p:vec3f)->f32{
 let sun=(transpose(g.body)*vec4f(g.sun.xyz,0.)).xyz;
 let q=p.xy+vec2f(0.,.14);
 let a=dot(sun.xy,sun.xy);
 let h=dot(q,sun.xy);
 let t=(-h+sqrt(max(0.,h*h-a*(dot(q,q)-.615*.615))))/max(.00001,a);
 let hit=p+t*sun;
 let hoop=hit.z-(hit.y+.14)*.415;
 let soft=.008+.014*t;
 let rim=smoothstep(.016,.03+soft,abs(hoop+.64))*smoothstep(.021,.037+soft,abs(hoop-.24));
 let vis=smoothstep(-.116,-.069,hit.y)*smoothstep(.569,.62,length(hit.xy+vec2f(0.,.14)));
 let k=(-.092-p.y)/max(.001,sun.y);
 let hood=abs(p.xz+sun.xz*k-vec2f(0.,-.774))-vec2f(.613,.155);
 let mask=select(1.,smoothstep(-.012,.009,max(hood.x,hood.y)),k>0. && sun.y>.001);
 return .19+.81*vis*rim*mask;
}
// Independent analogue instruments. Radial coordinates keep the needle
// anchored to the model during free look and on non-square phone displays.
fn standby(p:vec2f,right:bool)->vec3f{
 let r=length(p);
 let a=atan2(p.x,p.y+.00001);
 let u=(a+2.45)/4.9;
 let value=select(g.panel.x,g.flight.y,right);
 let scale=select(500.,10000.,right);
 let power=g.page.w;
 let aa=clamp(length(fwidth(p)),.012,.14);
 let light=vec3f(.62,.83,.84)*power;
 var dial=mix(vec3f(.01,.026,.039),vec3f(.001,.005,.009),smoothstep(.21,.98,r));
 let arc=1.-smoothstep(.009,.009+aa,abs(r-.912));
 let major=abs(fract(u*10.+.5)-.5);
 let minor=abs(fract(u*50.+.5)-.5);
 if u>=0. && u<=1.{
    let marking=max((1.-smoothstep(.018,.019+aa,major))*smoothstep(.65,.72,r),
        (1.-smoothstep(.06,.06+aa*3.,minor))*smoothstep(.77,.81,r));
    dial+=light*marking*(1.-smoothstep(.88,.935,r));
    dial+=select(cyan,amber,u>.88)*arc*power;
 }
 let digits=readout((p-vec2f(0.,-.423))/.161,value,select(3,4,right));
 let name=select(vec4u(32u,77u,47u,83u),vec4u(65u,71u,76u,32u),right);
 dial+=light*(digits+label4((p-vec2f(0.,.39))/1.12,name));
 let v=rotate(p,(sat(value/scale)-.5)*4.9);
 dial=mix(dial,amber*1.5*power,line2(v,vec2f(0.,-.2),vec2f(0.,.76),.029+aa*.45));
 dial=mix(dial,vec3f(.26,.31,.34),1.-smoothstep(.078,.10,r));
 dial=mix(dial,vec3f(.017,.027,.03),1.-smoothstep(.047,.064,r));
 return dial;
}
@fragment fn deck_fs(s:Surface)->@location(0) vec4f{
 let id=s.part;
 let p=s.local;
 let n=normalize(s.n);
 let eye=normalize(g.eye.xyz-s.p);
 let glint=sat(dot(n,normalize(g.sun.xyz+eye)));
 let top=sat(dot(n,g.body[1].xyz));
 if id>=11.&&id<=13.&&p.z>-.613 {
    let u=(p.xy-vec2f((id-12.)*.338,-.297))/.125;
    let bezel=smoothstep(.82,1.,max(abs(u.x),abs(u.y)));
    let coat=(.12+bezel)*(.06+.84*pow(1.-sat(dot(n,eye)),3.));
    let sky=min(skyBase(reflect(-eye,n)),vec3f(1.));
    let screen=display(u,id);
    let lens=1.-.14*bezel-.06*dot(u,u);
    let edgeLight=vec3f(.014,.074,.077)*g.page.w*bezel*(.43+.49*u.y);
    return tonemap(screen*1.32*g.page.w*lens+coat*sky*.53+edgeLight);
 }
 if id==25.||id==26.{
    let uv=(p.xy-vec2f(select(-.224,.224,id==26.),-.548))/.052;
    let coat=skyBase(reflect(-eye,n))*.053*(1.+.42*uv.y);
    return tonemap(standby(uv,id==26.)+coat);
 }
 if id==15.{return tonemap(s.paint.rgb*1.53*g.page.w);}
 if id>=19.&&id<=21.{
    let moving=g.controls.w>.016 && g.controls.w<.985;
    let wheel=g.gear[u32(id-19.)];
    let state=select(vec3f(.034,.07,.072),mint*(.77+.76*sat(wheel*7.)),g.controls.w>=.985);
    return tonemap(select(state,amber*(.62+.42*sin(g.eye.w*15.)),moving)*g.page.w);
 }
 if id==22. {return tonemap(select(vec3f(.08,.05,.025),amber*1.52,g.panel.w>1.)*g.page.w);}
 let rough=s.paint.w;
 let brush=vec2f(p.x+p.z*.44,p.y+p.z*.76);
 let grain=1.-smoothstep(.0005,.0032,length(fwidth(brush)));
 let wave=rotate(brush,.72)*1580.;
 let threads=cos(wave.x)*sin(wave.y);
 let weave=1.-smoothstep(.064,.19,abs(rough-.56));
 let metal=.67+.32*(1.-smoothstep(.24,.63,rough));
 let fibre=.91+.17*noise(brush*422.)+weave*threads*.185*grain;
 let linear=1.+grain*.23*metal*(noise(brush*vec2f(23.,700.))-.5);
 // Twilight: no solar penumbra projection; direct and glint terms vanish.
 let nosun=no_direct_sun();
 var reach=0.;
 if !nosun {reach=deck_light(p);}
 let sun=sat(dot(n,g.sun.xyz))*reach;
 let rim=pow(1.-sat(dot(n,eye)),3.);
 let environment=reflect(-eye,n);
 let light=skyBase(environment);
 let lacquer=metal*(.31+.69*rim);
 let steel=mix(vec3f(dot(s.paint.rgb,vec3f(.21,.72,.07))),s.paint.rgb,.17);
 var c=steel*fibre*linear*(vec3f(.168,.212,.25)*(.74+.76*top)+sunColor()*(.4+.54*top)*sun);
 c+=vec3f(.016,.026,.033)*rim+sunColor()*reach*pow(glint,mix(36.,192.,metal))*(.038+.29*metal);
 var env=light;
 // Trace only polished, outward-facing trim. Opaque panels and the three
 // instruments above never issue a ray or inherit this surface treatment.
 if g.optics.x>.5 && rough<.51 && dot(environment,g.body[1].xyz)>.14 && (rim>.08 || rough<.34) {
    let origin=g.origin.xyz+s.p+.12*n;
    if at_night() {
        env+=night_air_reflection(origin,n,environment,.34)*.85;
    } else {
        let hit=city_ray(origin,environment,620.);
        if hit.d<620. {
            let incident=.16+select(.69*sat(dot(hit.face,g.sun.xyz)),0.,nosun);
            env=mix(light,hit.color.rgb*incident,1.-smoothstep(410.,620.,hit.d));
        }
    }
 }
 let brushed=mix(vec3f(dot(env,vec3f(.21,.72,.07))),env,.34);
 c+=min(brushed,vec3f(1.4))*(lacquer*.48+.009*weave)*(1.-.85*rough)*linear;
 c+=vec3f(.009,.021,.019)*g.page.w*sat(1.-abs(p.z+.56)*5.)*sat(-p.y*4.);
 return tonemap(c*select(vec3f(1.),vec3f(.21,.31,.49),at_night()));
}
@vertex fn glass_vs(@builtin(vertex_index) id:u32)->Surface{
 let uv=corner(id%6u);
 let p=vec3f(uv.x*(.158+uv.y*.009),uv.y*.106+.012,-.767-uv.y*.016);
 return deck_vertex(p,vec3f(0.,0.,1.),vec4f(uv,0.,1.),18.);
}
@fragment fn glass_fs(s:Surface)->@location(0) vec4f{
 // A distant virtual image is clipped by the real glass. Use the viewing
 // ray in seat space, so a translated head moves the frame, not the symbols.
 let ray=(transpose(g.body)*vec4f(s.p-g.eye.xyz,0.)).xyz;
 let plane=ray.xy*(.767/max(.0001,-ray.z));
 let q=plane/vec2f(.158,.106);
 // Elevation belongs to the horizon, not to the rectangular glass.
 // A five-degree rung remains horizontal in the world at any bank angle.
 let up=vec2f(g.body[0].y,g.body[1].y);
 let across=dot(plane,vec2f(up.y,-up.x))/max(.0001,length(up))/.158;
 let elevation=asin(clamp(normalize(s.p-g.eye.xyz).y,-1.,1.));
 let stripe=abs(fract(elevation/radians(5.)+.5)-.5);
 let bars=select(0.,.86*(1.-smoothstep(.009,.035,stripe)),abs(across)>.14&&abs(across)<.32);
 let crosshair=max(line2(q,vec2f(-.046,0.),vec2f(.046,0.),.012),line2(q,vec2f(0.,-.056),vec2f(0.,.056),.014));
 let speed=(transpose(g.body)*vec4f(g.direction.xyz,0.)).xyz;
 let fpv=(plane-speed.xy*(.767/max(.05,-speed.z)))/.106;
 let wings=max(line2(abs(fpv),vec2f(.061,0.),vec2f(.174,0.),.017),line2(fpv,vec2f(0.,.06),vec2f(0.,.115),.017));
 let path=max(wings,1.-smoothstep(.008,.019,abs(length(fpv)-.069)));
 let sym=max(crosshair,select(0.,path,speed.z< -.25 && g.panel.x>4.));
 let spd=readout((q-vec2f(-.647,.3))/vec2f(.098,.149),g.panel.x,3);
 let alt=readout((q-vec2f(.647,.3))/vec2f(.085,.116),g.flight.y,4);
 let hdg=readout((q-vec2f(0.,.76))/vec2f(.087,.124),g.panel.y,3);
 let tick=select(0.,.79,abs(q.x)>.83&&abs(q.x)<.91&&abs(q.y)<.57&&abs(fract(q.y*7.0)-.5)<.086);
 let aoa=readout((q-vec2f(-.648,-.335))/vec2f(.082,.106),degrees(g.aero.y),2);
 let load=readout((q-vec2f(.646,-.335))/vec2f(.082,.106),g.engine.w*10.,2);
 let signs=select(0.,.8,(g.aero.y<0. && abs(q.x+.771)<.029 && abs(q.y+.335)<.009)||(g.engine.w<0. && abs(q.x-.52)<.029 && abs(q.y+.335)<.009));
 let label=max(label4((q-vec2f(-.64,-.495))/.551,vec4u(32u,65u,79u,65u)),label4((q-vec2f(.64,-.495))/.551,vec4u(32u,71u,32u,32u)));
 let decimal=1.-smoothstep(.012,.022,length((q-vec2f(.646,-.39))*vec2f(1.46,1.)));
 let telemetry=max(max(aoa,load),max(signs,max(label,decimal)));
 let d=max(telemetry,max(tick,max(max(max(bars,sym),max(spd,alt)),hdg)));
 let k=sat(.6-abs(s.paint.x+s.paint.y*.36+.53));
 let shade=max(smoothstep(.18,.28,abs(q.x))*smoothstep(.17,.25,q.y)*(1.-smoothstep(.39,.49,q.y)),smoothstep(.54,.65,q.y)*(1.-smoothstep(.86,.946,q.y)));
 let edge=smoothstep(.957,.997,max(abs(s.paint.x),abs(s.paint.y)));
 let tint=mix(vec3f(.005,.041,.061),vec3f(.216,.486,.513),edge*.49);
 // Premultiplied transmission plus light from the optical projector.
 // Preserve the central flight view. Tint only the readout rectangles
 // when bright sky or cloud fills the lens behind them.
 let outlook=normalize(s.p-g.eye.xyz);
 let sky=sat(.83+outlook.y*.74)*(.37+.63*g.sun.w);
 let surround=abs(abs(q.x)-.637);
 let field=(1.-smoothstep(.147,.207,surround))*(1.-smoothstep(.122,.19,abs(q.y+.343)));
 let opacity=.112+.078*k+max(field*.76,shade)*(.27+.26*sky)+edge*.18;
 let projector=vec3f(.055,1.,.39)*g.page.w*(1.+.115*sky);
 return vec4f(tint*opacity+projector*d,opacity+(1.-opacity)*d*.94);
}

// A curved outer windscreen with transparent depth-tested highlights. All
// texture coordinates are on the shell, never a headset-space overlay.
@vertex fn windscreen_vs(@builtin(vertex_index) index:u32)->Surface{
 let cell=index/6u;
 let grid=vec2f(f32(cell%56u),f32(cell/56u))+.5+.5*corner(index%6u);
 let phi=(grid.x/56.-.5)*2.*PI;
 let theta=grid.y*PI/40.;
 let radius=vec3f(.655,.666,1.311);
 let v=vec3f(sin(phi)*cos(theta),sin(theta),-cos(phi)*cos(theta));
 let p=vec3f(0.,-.149,-.29)+radius*v;
 return deck_vertex(p,normalize(v/radius),vec4f(phi,theta,0.,0.),24.);
}
@fragment fn windscreen_fs(s:Surface)->@location(0) vec4f{
 let ray=normalize(s.p-g.eye.xyz);
 let n=normalize(s.n);
 let facing=sat(dot(n,ray));
 let rim=pow(1.-facing,3.);
 let shine=sat(dot(reflect(ray,n),-g.sun.xyz));
 let sky=skyBase(reflect(-ray,n));
 let uv=s.paint.xy;
 let scuff=smoothstep(.76,.99,noise(uv*vec2f(18.,410.)+vec2f(uv.y,uv.x*.56)*91.));
 let sun=pow(shine,92.)*(.024+.25*scuff)+.10*pow(shine,650.);
 let outside=g.origin.xyz;
 let sea=(1.-smoothstep(1.,19.,outside.y))*(1.-smoothstep(-.3,1.,bed(outside.xz)));
 var wet=sea*.46;
 if outside.y>LOW && outside.y<HIGH {wet=max(wet,field(outside));}
 let drizzle=smoothstep(1.2,1.99,g.climate.x)*(1.-smoothstep(1180.,1980.,outside.y));
 wet=max(wet*smoothstep(12.,86.,g.panel.x),drizzle*.78);
 let pane=smoothstep(-.115,-.064,s.local.y);
 let fresnel=vec3f(.22,.45,.68)*min(sky,vec3f(1.))*(.05+.28*rim);
 var c=fresnel+sun*sunColor();
 var alpha=.021+.077*rim;
 if wet>.002{
    let angle=abs(uv.x);
    let slope=uv.y-.36*angle;
    let cell=vec2f(angle*21.,slope*35.);
    let lane=floor(cell.y);
    let speed=(.73+hash(lane+37.))*(.64+g.panel.x*.004);
    let grid=cell-vec2f(g.eye.w*speed+23.*hash(lane),0.);
    let id=floor(grid);
    let seed=noise(id*3.27);
    let bead=(fract(grid)-vec2f(.53,.29+.4*hash(id.x+id.y*36.)))*vec2f(.73,1.1);
    let r=length(bead)/(.038+.102*seed);
    let k=smoothstep(.82-.48*wet,1.,seed)*smoothstep(.17,.86,angle)*(1.-smoothstep(1.12,1.48,angle));
    let spark=smoothstep(-.08,.05,bead.y)*exp(-9.*abs(r-.78))+.7*exp(-69.*dot(bead-.023,bead-.023));
    let streak=exp(-89.*abs(bead.y))*smoothstep(-.35,-.18,bead.x)*(1.-smoothstep(-.17,.04,bead.x));
    let spread=.66+.34*sin(g.eye.w*2.1+seed*9.);
    c+=k*vec3f(.65,.84,1.)*(spark*.43+.16*drizzle*streak*spread);
    alpha+=k*.295*(1.-smoothstep(.68,1.21,r));
 }
 return vec4f(c,alpha)*pane;
}
// Fixed part=3.5 pages store the integer material in the class byte.

struct Facade {
 @location(0) p:vec3f, @location(1) normal_material:vec4i,
 @location(2) u:f32, @location(3) vw:vec2i,
}
@vertex fn facade_vs(a:Facade)->Surface{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return place(unpack_survey(packed));
}
@vertex fn facade_depth_vs(a:Facade)->@builtin(position) vec4f{
 return g.district*vec4f(a.p-g.origin.xyz,1.);
}
