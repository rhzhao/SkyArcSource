// A2 entries are static material integrals. No view, sun, lamp or sky term
// is stored. The two contributors may retire in different 448 m districts.
struct A2Material {wall:vec4f, pane:vec4f}
fn a2_material(key:f32,p:vec3f,n:vec3f)->A2Material {
 var m=A2Material(vec4f(0.),vec4f(0.));
 if key<.5 || g.origin.w>.5 || g.optics.x<.5 || g.canopy_origin.z>.5 {return m;}
 let end=arrayLength(&flightTree);
 let span=u32(round(key));
 if span<25u || span>end {return m;}
 let head=end-span;
 let frame=flightTree[head];
 let axial=abs(dot(n.xz,frame.zw))>.70710678;
 let normal=select(vec2f(-frame.w,frame.z),frame.zw,axial);
 let flip=dot(p.xz-frame.xy,normal)<0.;
 let side=select(2u,0u,axial)+select(0u,1u,flip);
 let first=head+1u+6u*side;
 for(var j=0u;j<2u;j++) {
   let slot=first+3u*j;
   let tile=flightTree[slot];
   if tile.w<=0. {break;}
   let d=tile.xyz-g.origin.xyz-g.eye.xyz;
   if dot(d,d)>tile.w {
      m.wall+=flightTree[slot+1u];
      m.pane+=flightTree[slot+2u];
   }
 }
 return m;
}
