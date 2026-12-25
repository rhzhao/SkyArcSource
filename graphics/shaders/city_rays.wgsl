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
// gpu/city_bounds.rs turns this on when it makes the scene text.
const CITY_BOUNDS:bool=false;
// For every cell a walk can still reach. x: end when the rest of the ray stays
// above. y: end when a falling ray is below. Zeros: no table, no bound.
fn city_bounds_at(cell:vec2i,step:vec2i)->vec2f{
 let c=clamp(cell,vec2i(0),vec2i(767))/vec2i(12);
 let quadrant=select(0,1,step.x>0)+select(0,2,step.y>0);
 let v=blocks[arrayLength(&blocks)-16384u+u32(4*(c.x+64*c.y)+quadrant)].xy;
 return select(vec2f(1e9,-1e9),v,v.x>v.y);
}
fn city_query(p:vec3f,ray:vec3f,limit:f32,shadow:bool)->CityHit{
 var hit=CityHit(limit,vec3f(0.),vec4f(0.));
 let uv=(p.xz+24576.)/64.;
 var cell=vec2i(floor(uv));
 let step=select(vec2i(-1),vec2i(1),ray.xz>=vec2f(0.));
 let delta=64./max(abs(ray.xz),vec2f(.000001));
 var next=delta*select(fract(uv),1.-fract(uv),step>vec2i(0));
 var bounds=vec2f(1e9,-1e9);
 if CITY_BOUNDS {
   bounds=city_bounds_at(cell,step);
   if ray.y>=0. {bounds.y=-1e9;}
 }
 var start=0.;
 for(var k=0;k<27;k++){
   if any(cell<vec2i(0)) || any(cell>=vec2i(768)) || start>=hit.d { break; }
   if CITY_BOUNDS && (p.y+min(ray.y*start,ray.y*hit.d)>=bounds.x || p.y+ray.y*start<bounds.y) { break; }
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
    let glazing=vec3f(.022,.048,.072)+sky_from(q,reflect(ray,hit.face))*.19;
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
