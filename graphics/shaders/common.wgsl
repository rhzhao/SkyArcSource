struct Globals {
 vp:mat4x4f, inv:mat4x4f, body:mat4x4f, light:mat4x4f,district:mat4x4f,
 eye:vec4f, origin:vec4f, sun:vec4f, controls:vec4f, power:vec4f, gear:vec4f,
 size:vec4f, direction:vec4f, pavement:array<vec4f,3>, flight:vec4f, panel:vec4f, engine:vec4f, seat:vec4f,
 page:vec4f,system:vec4f,tanks:vec4f,pulse:vec4f,aero:vec4f,
}
@group(0) @binding(0) var<uniform> g:Globals;
@group(0) @binding(1) var noise_tex:texture_2d<f32>;
@group(0) @binding(2) var repeat_samp:sampler;
@group(0) @binding(3) var height_tex:texture_2d<f32>;
@group(0) @binding(4) var letters:texture_2d<f32>;
@group(1) @binding(0) var shadow_tex:texture_depth_2d;
@group(1) @binding(1) var shadow_sampler:sampler_comparison;
@group(1) @binding(2) var sky_volume:texture_2d<f32>;
@group(1) @binding(3) var district_depth:texture_depth_2d;
struct MeshIn{@location(0) p:vec3f,@location(1) n:vec3f,@location(2) c:vec4f,@location(3) part:f32}
struct Surface{
 @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,
 @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32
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
 let uv=clamp(xz/32.+512.,vec2f(0.),vec2f(1023.999));
 let m=vec2i(uv);let d=fract(uv);
 let a=textureLoad(height_tex,m,0).r;let b=textureLoad(height_tex,m+vec2i(1,0),0).r;
 let c=textureLoad(height_tex,m+vec2i(0,1),0).r;let e=textureLoad(height_tex,m+vec2i(1),0).r;
 return select(a+(b-a)*d.x+(c-a)*d.y,e+(c-e)*(1.-d.x)+(b-e)*(1.-d.y),d.x+d.y>1.);
}
fn district_shadow(p:vec3f)->f32{
 let v=g.district*vec4f(p,1.);
 let uv=v.xy*vec2f(.5,-.5)+.5;
 let edge=max(abs(uv.x-.5),abs(uv.y-.5));
 if edge>.498||v.z<=0.||v.z>=1.{return 1.;}
 let visibility=textureSampleCompareLevel(district_depth,shadow_sampler,uv,v.z-.00049);
 return mix(.26+.74*visibility,1.,smoothstep(.424,.495,edge));
}
fn shadow(p:vec3f,bias:f32)->f32{
 let v=g.light*vec4f(p,1.);
 let uv=v.xy*vec2f(.5,-.5)+.5;
 if any(abs(uv-.5)>vec2f(.499))||v.z>1.||v.z<0.{return 1.;}
 var a=0.;
 for(var j=-1;j<=1;j++){for(var i=-1;i<=1;i++){
    a+=textureSampleCompareLevel(shadow_tex,shadow_sampler,uv+vec2f(f32(i),f32(j))/1536.,v.z-bias);
 }}
 let edge=max(abs(uv.x-.5),abs(uv.y-.5));
 return mix(a/9.,1.,smoothstep(.405,.497,edge));
}
fn tonemap(c:vec3f)->vec4f{
 let x=max(vec3f(.0),c*1.02);
 return vec4f(clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),vec3f(.0),vec3f(1.)),1.);
}
fn sunColor()->vec3f{return mix(vec3f(1.,.592,.303),vec3f(1.05,.959,.833),g.sun.w);}
fn horizon()->vec3f{return mix(vec3f(.49,.364,.294),vec3f(.43,.563,.687),g.sun.w);}
fn skyBase(rd:vec3f)->vec3f{
 let a=sat(dot(rd,g.sun.xyz));
 let y=max(rd.y,0.);
 let clear=mix(vec3f(.024,.096,.202),vec3f(.015,.094,.295),g.sun.w);
 var c=mix(horizon(),clear,1.-exp(-y*6.2));
 c+=sunColor()*(.23*pow(a,4.)+.544*pow(a,23.)+.86*pow(a,162.)+1.02*pow(a,920.));
 return c;
}
fn fog(c:vec3f,p:vec3f)->vec3f{
 let ray=p-g.eye.xyz;
 let h=max(0.,g.origin.y+(p.y+g.eye.y)*.5);
 let attenuation=length(ray)*(.000034+.000038*exp(-h*.0025));
 let hue=mix(horizon(),skyBase(normalize(ray)),.36)*vec3f(.80,.85,.937);
 return aerial_clouds(mix(c,hue,1.-exp(-attenuation)),p,ray);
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
 return (p+vec3f(9.6+shear*5.,.25,-3.2)*g.eye.w)*vec3f(.00037,.00064,.00037)+vec3f(0.,42.,3.81);
}
fn mass(q:vec3f)->f32{return .59*noise3(q)+.26*noise3(q*2.16)+.125*noise3(q*4.48);}
fn field(pos:vec3f)->f32{
 let q=wind_coord(pos);
 let h=(pos.y-LOW)/(HIGH-LOW);
 let b=noise3(q*10.1+vec3f(0.,-g.eye.w*.009,0.));
 let curl=noise3(q*23.+b);
 let details=.085*b+.051*curl+.027*noise3(q*53.-curl);
 let d=mass(q)+details-.576-.285*sq((pos.y-2660.)/958.);
 return sat(d*7.8)*smoothstep(.0,.21,h)*(1.-smoothstep(.69,1.,h));
}
fn sun_visibility(p:vec3f)->f32{
 if p.y>=HIGH{return 1.;}
 let q=wind_coord(p+g.sun.xyz*max(0.,(2600.-p.y)/g.sun.y));
 return 1.-smoothstep(.463,.695,mass(q))*.43;
}
fn interval(y:f32,dy:f32,max_dist:f32)->vec2f{
 let inv=select(-1.,1.,dy>=0.)/max(.00001,abs(dy));
 let a=(LOW-y)*inv;let b=(HIGH-y)*inv;
 return vec2f(max(0.,min(a,b)),min(max(a,b),max_dist));
}
fn density_color(pl:vec3f,den:f32,sun:f32)->vec3f{
 let k=sat((pl.y-1770.)*.00056);
 let a=field(pl+g.sun.xyz*123.);
 let b=sat((mass(wind_coord(pl+g.sun.xyz*440.))-.46)*5.);
 let direct=exp(-1.63*a-1.15*b);
 let edge=sat(.49+(den-a)*.67);
 let skylight=mix(vec3f(.095,.132,.204),vec3f(.432,.536,.64),k);
 let forward=.55+pow(sun,7.)*.96+pow(sun,32.)*1.84;
 return skylight+sunColor()*(.085+direct*(.69+.49*edge)*forward+.21*edge);
}
// Non-uniform ray intervals concentrate samples close to the eye inside the layer.
// RGB stores premultiplied in-scattering. A stores residual transmittance.
fn volume(p:vec3f,rd:vec3f,span:vec2f,seed:f32,n:i32)->vec4f{
 if span.y<=span.x{return vec4f(0.,0.,0.,1.);}
 let sun=sat(dot(rd,g.sun.xyz));
 let distant=skyBase(rd);
 var trans=1.;var inscatter=vec3f(0.);
 var a=span.x;
 for(var i=1;i<=n;i++){
   let u=f32(i)/f32(n);
   let b=mix(span.x,span.y,u*(.18+u*.82));
   let t=mix(a,b,seed);
   let pl=p+rd*t;
   let den=field(pl);
   if den>.0005{
     let lighting=density_color(pl,den,sun);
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
 return volume(p,rd,interval(p.y,rd.y,35600.),.5+(jitter-.5)*.48,select(32,52,p.y>1300.));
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
 let clip=g.vp*vec4f(p,1.);
 var fogbank=sky_lookup(clip.xy/clip.w*vec2f(.5,-.5)+.5);
 if limit<span.y{
   // Stop at solid surfaces, including mountain peaks embedded in a cloud.
   fogbank=volume(eye,rd,vec2f(span.x,limit),.5,12);
 }
 return c*fogbank.a+fogbank.rgb;
}
@fragment fn sky_fs(in:Quad)->@location(0) vec4f{
 let rd=ray_direction(in.uv);let p=g.eye.xyz+g.origin.xyz;
 let sun=sat(dot(rd,g.sun.xyz));
 var col=skyBase(rd);
 if rd.y>.004 {
    let u=p.xz*.00014+rd.xz/(rd.y+.39)*1.24;
    col+=vec3f(.049,.061,.08)*smoothstep(.425,.78,fbm(u*vec2f(2.,6.)));
 }
 col+=sunColor()*(smoothstep(.999932,.999956,sun)*8.+pow(sun,6300.)*2.);
 var layer=sky_lookup(in.uv*vec2f(.5,-.5)+.5);
 if g.origin.w>.5{layer=volume(p,rd,interval(p.y,rd.y,35600.),.5,12);}
 return tonemap(col*layer.a+layer.rgb);
}
