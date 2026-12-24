// Edge-directed spatial antialiasing and a small lens falloff in linear light.
@group(0) @binding(0) var frame_tex:texture_2d<f32>;
@group(0) @binding(1) var linear_sampler:sampler;
struct Screen{@builtin(position) clip:vec4f,@location(0) uv:vec2f}
@vertex fn vs(@builtin(vertex_index) id:u32)->Screen{
 let p=vec2f(f32((id<<1u)&2u),f32(id&2u));
 return Screen(vec4f(p*2.-1.,0.,1.),vec2f(p.x,1.-p.y));
}
fn lum(c:vec3f)->f32{return dot(c,vec3f(.262,.674,.064));}
fn rgb(uv:vec2f)->vec3f{return textureSampleLevel(frame_tex,linear_sampler,uv,0.).rgb;}
fn finish_color(s:Screen,aa:bool)->vec4f{
 let d=1./vec2f(textureDimensions(frame_tex));
 let p=s.uv;
 var c=rgb(p);
 if aa {
 let m=lum(c);
 let a=lum(rgb(p-d));let b=lum(rgb(p+vec2f(d.x,-d.y)));
 let f=lum(rgb(p+vec2f(-d.x,d.y)));let h=lum(rgb(p+d));
 let lo=min(m,min(min(a,b),min(f,h)));let hi=max(m,max(max(a,b),max(f,h)));
 if hi-lo>max(.03125,hi*.121){
    let grad=vec2f(f+h-a-b,a+f-b-h);
    let denom=min(abs(grad.x),abs(grad.y))+max(.008,(a+b+f+h)*.03125);
    let t=d*clamp(grad/denom,vec2f(-6.),vec2f(6.));
    let narrow=(rgb(p-t/6.)+rgb(p+t/6.))*.5;
    let broad=narrow*.5+(rgb(p-t*.5)+rgb(p+t*.5))*.25;
    c=mix(c,select(broad,narrow,lum(broad)<lo||lum(broad)>hi),.73);
 }
 }
 let edge=dot(p-.5,p-.5);
 c=mix(vec3f(lum(c)),c,1.12);
 c*=1.012-.29*edge;
 return vec4f(c,1.);
}
@fragment fn fs(s:Screen)->@location(0) vec4f{return finish_color(s,true);}
@fragment fn color_only(s:Screen)->@location(0) vec4f{return finish_color(s,false);}
