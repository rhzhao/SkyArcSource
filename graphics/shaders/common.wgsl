struct Globals {
 vp:mat4x4f, inv:mat4x4f, body:mat4x4f, light:mat4x4f,
 eye:vec4f, origin:vec4f, sun:vec4f, controls:vec4f, power:vec4f, gear:vec4f,
 size:vec4f, direction:vec4f,
}
@group(0) @binding(0) var<uniform> g:Globals;
@group(0) @binding(1) var noise_tex:texture_2d<f32>;
@group(0) @binding(2) var repeat_samp:sampler;
@group(0) @binding(3) var height_tex:texture_2d<f32>;
@group(1) @binding(0) var shadow_tex:texture_depth_2d;
@group(1) @binding(1) var shadow_sampler:sampler_comparison;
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
fn shadow(p:vec3f,bias:f32)->f32{
 let v=g.light*vec4f(p,1.);
 let uv=v.xy*vec2f(.5,-.5)+.5;
 if any(abs(uv-.5)>vec2f(.499))||v.z>1.||v.z<0.{return 1.;}
 var a=0.;
 for(var j=-1;j<=1;j++){for(var i=-1;i<=1;i++){
    a+=textureSampleCompareLevel(shadow_tex,shadow_sampler,uv+vec2f(f32(i),f32(j))/1536.,v.z-bias);
 }}
 return a/9.;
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
 return mix(c,hue,1.-exp(-attenuation));
}
struct Quad { @builtin(position) clip:vec4f,@location(0) uv:vec2f }
@vertex fn sky_vs(@builtin(vertex_index) i:u32)->Quad{
 let xy=vec2f(f32((i<<1u)&2u),f32(i&2u))*2.-1.;
 return Quad(vec4f(xy,0.,1.),xy);
}
fn field(p:vec3f)->f32{
 let q=p*vec3f(.00037,.00064,.00037)+vec3f(g.eye.w*.003,42.,3.81);
 let d=abs(p.y-2660.)/950.;
 let a=noise3(q)*.59+noise3(q*2.16)*.265+noise3(q*4.48)*.12+noise3(q*10.2)*.064+noise3(q*23.)*.033;
 return sat((a-.563-d*d*.286)*6.95);
}
@fragment fn sky_fs(in:Quad)->@location(0) vec4f{
 let h=g.inv*vec4f(in.uv,.5,1.);
 let rd=normalize(h.xyz/h.w-g.eye.xyz);
 let p=g.eye.xyz+g.origin.xyz;
 let sun=sat(dot(rd,g.sun.xyz));
 var col=skyBase(rd);
 if rd.y>.004 {
    let u=p.xz*.00014+rd.xz/(rd.y+.39)*1.24;
    col+=vec3f(.049,.061,.08)*smoothstep(.425,.78,fbm(u*vec2f(2.,6.)));
 }
 col+=sunColor()*(smoothstep(.999932,.999956,sun)*8.+pow(sun,6300.)*2.);
 if rd.y>.005||p.y>1700.{
    let a=(1690.-p.y)/rd.y;let b=(3630.-p.y)/rd.y;
    let start=max(min(a,b),0.);let stop=min(max(a,b),42000.);
    if stop>start{
        let dt=(stop-start)/40.;
        let jitter=(fract(52.982*fract(dot(in.clip.xy,vec2f(.06711056,.00583715))))-.5)*.68;
        var trans=1.;var clouds=vec3f(0.);
        for(var i=0;i<40;i++){
            let pl=p+rd*(start+(f32(i)+.5+jitter)*dt);
            let den=field(pl);
            if den>.001{
                let lit=sat(.65+(den-field(pl+g.sun.xyz*250.))*.93);
                let k=sat((pl.y-1810.)*.00068);
                let c=mix(vec3f(.17,.216,.325),vec3f(.51,.554,.63),k)+sunColor()*lit*(.47+k*.8+pow(sun,6.)*.73);
                let alpha=1.-exp(-den*dt*.00345);
                clouds+=mix(c,col,smoothstep(5300.,22500.,length(pl-p))*.89)*trans*alpha;
                trans*=1.-alpha;
                if trans<.018{break;}
            }
        }
        col=col*trans+clouds;
    }
 }
 return tonemap(col);
}
