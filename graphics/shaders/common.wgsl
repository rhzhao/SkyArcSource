struct Globals {
 vp:mat4x4f, inv:mat4x4f, body:mat4x4f, light:mat4x4f,district:mat4x4f,
 eye:vec4f, origin:vec4f, sun:vec4f, controls:vec4f, tail:vec4f, flap:vec4f, power:vec4f, gear:vec4f,
 size:vec4f, direction:vec4f, pavement:array<vec4f,3>, flight:vec4f, panel:vec4f, engine:vec4f, seat:vec4f,
 page:vec4f,system:vec4f,tanks:vec4f,pulse:vec4f,aero:vec4f,climate:vec4f,optics:vec4f,atmosphere:vec4f,fjord:array<vec4f,3>,canopy_origin:vec4f, parallel_field:vec4f,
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
// 1 m samples, 32 m interior, one texel gutter. Header and compact pages
// are one R16Uint texture. Height increases *towards* the sun. The same
// page is used by roads, walls, trees, traffic, water and moving receivers.
@group(0) @binding(9) var day_atlas:texture_2d<u32>;
fn day_slot(cell:vec2i)->u32 {
 let index=u32(cell.y*1536+cell.x);
 return textureLoad(day_atlas,vec2i(i32(index&4095u),i32(index>>12u)),0).r;
}
fn day_shadow(p:vec3f,dist:f32,n:vec3f)->f32 {
 if dist>=3250. || p.y>4200. {return 1.;}
 let ray=g.sun.xz/g.sun.y;
 let q=p.xz-p.y*ray+24576.;
 if any(q<vec2f(0.)) || any(q>=vec2f(49152.)){return 1.;}
 var cell=vec2i(q)/32;
 var slot=day_slot(cell);
 if slot==0u {
   // An empty page has no gutter. In its outer half metre, use the
   // neighbour's gutter for all four taps, including diagonal corners.
   let fringe=q-vec2f(cell)*32.-.5;
   let delta=vec2i(select(vec2f(0.),sign(fringe-15.5),abs(fringe-15.5)>vec2f(15.5)));
   if all(delta==vec2i(0)){return 1.;}
   let adj=clamp(cell+delta,vec2i(0),vec2i(1535));
   var chosen=adj;
   slot=day_slot(chosen);
   if slot==0u && all(adj!=cell) {
     chosen=vec2i(adj.x,cell.y);
     slot=day_slot(chosen);
     if slot==0u {chosen=vec2i(cell.x,adj.y);slot=day_slot(chosen);}
   }
   if slot==0u {return 1.;}
   cell=chosen;
 }
 let tile=vec2u((slot-1u)%120u,(slot-1u)/120u);
 let f=q-vec2f(cell)*32.-.5;
 let uv=vec2i(tile*34u)+vec2i(1,577)+vec2i(floor(f));
 let h=vec4f(f32(textureLoad(day_atlas,uv,0).x),
             f32(textureLoad(day_atlas,uv+vec2i(1,0),0).x),
             f32(textureLoad(day_atlas,uv+vec2i(0,1),0).x),
             f32(textureLoad(day_atlas,uv+vec2i(1,1),0).x));
 // Evaluate receiver height at each neighbouring sample. A constant bias
 // alone produces dark strips on sun-facing vertical facades.
 let w=fract(f);
 let d=n.y+dot(ray,n.xz);
 let grad=clamp(-n.xz/select(1.,d,abs(d)>.09),vec2f(-5.),vec2f(5.));
 let compare=(p.y+128.47-dot(grad,w)+vec4f(0.,grad.x,grad.y,grad.x+grad.y))*16.;
 let v=select(vec4f(0.),vec4f(1.),h>compare);
 let blocked=mix(mix(v.x,v.y,w.x),mix(v.z,v.w,w.x),w.y);
 return 1.-.94*blocked*(1.-smoothstep(2250.,3250.,dist));
}
fn district_shadow(p:vec3f)->f32{
 if at_night(){return 1.;}
 if g.sun.w>.5 {return day_shadow(p+g.origin.xyz,length(p-g.eye.xyz),vec3f(0.,1.,0.));}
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
fn at_night()->bool {return g.sun.w==0.;}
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
 let village=(p-vec2f(3456.,20544.))*.00065;
 return exp2(-dot(core,core))+.46*exp2(-dot(port,port))+.24*exp2(-dot(village,village));
}
fn sunColor()->vec3f{
 if at_night(){return vec3f(0.);}
 let dry=mix(vec3f(1.,.592,.303),vec3f(1.05,.959,.833),g.sun.w);
 return dry*(1.-.105*g.climate.x-.16*sat(g.climate.x-1.));
}
fn horizon()->vec3f{
 if at_night(){return vec3f(.008,.017,.042);}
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
 return horizon()*vec3f(.80,.853,.914)+sunColor()*aligned*(.043+.13*aligned);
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
 if transmittance<.002{return hue;}
 let eye=g.origin.xyz+g.eye.xyz;
 var shaded=c;
 if eye.x>3800. && eye.x<10300. && eye.z< -2700. && eye.z> -8500. {
   shaded=plunge_mist(c,eye,rd,d);
 }
 return aerial_clouds(mix(hue,shaded,transmittance),p,ray);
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
 if at_night(){return 0.;}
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
 }else if rd.y>.004 {
    let u=p.xz*.00014+rd.xz/(rd.y+.39)*1.24;
    let stretch=rotate(u,.28);
    let high=fbm(stretch*vec2f(2.,8.3));
    let feather=noise(stretch*vec2f(11.,43.)+high*2.85);
    let cirrus=smoothstep(.376,.809,high+.125*(feather-.5))*smoothstep(.003,.22,rd.y);
    col+=mix(vec3f(.15,.079,.06),vec3f(.093,.115,.128),g.sun.w)*cirrus;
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
 return tonemap(mix(col*layer.a+layer.rgb,marine_scatter(rd),max(coverage*veil,blanket)));
}
