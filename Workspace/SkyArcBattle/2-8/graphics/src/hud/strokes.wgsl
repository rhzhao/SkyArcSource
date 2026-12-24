// Antialiased vector shapes for the tactical display, in 1440-unit canvas space.
// Private to hud/strokes.rs. The scene and Apple shaders do not use this file.
struct Stroke{
 @builtin(position) pos:vec4f,
 @location(0) p:vec2f,
 @location(1) @interpolate(flat) shape:vec4f,
 @location(2) @interpolate(flat) color:vec4f,
 @location(3) @interpolate(flat) style:vec4f,
}
@vertex fn stroke_vs(@builtin(vertex_index) i:u32,@location(0) shape:vec4f,@location(1) color:vec4f,
 @location(2) style:vec4f,@location(3) canvas:vec2f)->Stroke{
 let u=vec2f(select(0.,1.,i==1u||i==4u||i==5u),select(0.,1.,i==2u||i==3u||i==5u));
 // Lines and boxes store two corners. The rest store a centre and a radius.
 var lo=min(shape.xy,shape.zw);
 var hi=max(shape.xy,shape.zw);
 let kind=i32(style.x);
 if kind==1||kind==3{lo=shape.xy-shape.z;hi=shape.xy+shape.z;}
 let pad=2.+select(0.,style.y,kind<2);
 let p=mix(lo-pad,hi+pad,u);
 return Stroke(vec4f(p/canvas*vec2f(2.,-2.)+vec2f(-1.,1.),0.,1.),p,shape,color,style);
}
fn line(p:vec2f,s:vec4f,width:f32)->f32{
 let ab=s.zw-s.xy;
 let len=max(length(ab),1e-4);
 let dir=ab/len;
 return length(p-s.xy-dir*clamp(dot(p-s.xy,dir),0.,len))-width*.5;
}
// Angles run clockwise from straight up, like a compass rose.
fn arc(p:vec2f,r:f32,width:f32,mid:f32,span:f32)->f32{
 let d=abs(length(p)-r)-width*.5;
 if span>=3.1415{return d;}
 let turn=atan2(p.x,-p.y)-mid;
 let delta=abs(atan2(sin(turn),cos(turn)));
 return max(d,(delta-span)*r);
}
fn panel(p:vec2f,s:vec4f,radius:f32,border:f32)->f32{
 let q=abs(p-(s.xy+s.zw)*.5)-abs(s.zw-s.xy)*.5+radius;
 let d=length(max(q,vec2f(0.)))+min(max(q.x,q.y),0.)-radius;
 return select(d,abs(d+border*.5)-border*.5,border>0.);
}
// Swept arrowhead with a notched tail.
fn dart(p:vec2f,size:f32,angle:f32,border:f32)->f32{
 let c=cos(angle);let s=sin(angle);
 let q=vec2f(abs(p.x*c+p.y*s),p.y*c-p.x*s);
 let n=vec2f(.9321,-.3625);
 let d=max(max(dot(q+vec2f(0.,size),n),q.y-size*.8),-dot(q-vec2f(0.,size*.35),n));
 return select(d,abs(d+border*.5)-border*.5,border>0.);
}
@fragment fn stroke_fs(s:Stroke)->@location(0) vec4f{
 let pixel=max(fwidth(s.p.x),1e-4);
 var d=0.;
 switch i32(s.style.x){
  case 0{d=line(s.p,s.shape,s.style.y);}
  case 1{d=arc(s.p-s.shape.xy,s.shape.z,s.style.y,s.style.z,s.style.w);}
  case 2{d=panel(s.p,s.shape,s.style.y,s.style.z);}
  default{d=dart(s.p-s.shape.xy,s.shape.z,s.style.y,s.style.z);}
 }
 return vec4f(s.color.rgb,s.color.a*clamp(.5-d/pixel,0.,1.));
}
