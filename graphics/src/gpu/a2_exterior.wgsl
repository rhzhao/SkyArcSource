// R2 static area integrals. A selected facade can have up to two parents.
// F = full projected area, R = retired area and 1-F = true bare material.
// Of the currently exposed backing only R/(1-F+R) should inherit a layer.
// Smooth mode anticipates retirement over the final 64 m of that parent.
// The peak factor also fades a fully clad wall when its last parent returns.
struct A2Material {wall:vec4f, pane:vec4f, optics:vec4f, weight:f32}
fn a2_material(key:f32,p:vec3f,n:vec3f)->A2Material {
 var m=A2Material(vec4f(0.),vec4f(0.),vec4f(0.),0.);
 if key<.5 || g.origin.w!=0. || g.optics.x!=1. || g.canopy_origin.z!=0. || g.flap.w!=0. || g.seat.z< -5. {return m;}
 let end=arrayLength(&flightTree);
 let span=u32(round(key))*33u;
 if span<33u || span>end {return m;}
 let head=end-span;
 let frame=flightTree[head];
 let axial=abs(dot(n.xz,frame.zw))>.70710678;
 let normal=select(vec2f(-frame.w,frame.z),frame.zw,axial);
 let flip=dot(p.xz-frame.xy,normal)<0.;
 let side=select(2u,0u,axial)+select(0u,1u,flip);
 let first=head+1u+8u*side;
 var full=0.;
 var peak=0.;
 for(var j=0u;j<2u;j++) {
   let slot=first+4u*j;
   let tile=flightTree[slot];
   if tile.w<=0. {break;}
   let d=tile.xyz-g.origin.xyz-g.eye.xyz;
   let wall=flightTree[slot+1u];
   let pane=flightTree[slot+2u];
   full+=wall.w+pane.w;
   let dd=dot(d,d);
   let hard=select(0.,1.,dd>tile.w*tile.w);
   var activeWeight=hard;
   if A2_SMOOTH {
      activeWeight=smoothstep(sq(tile.w-64.),sq(tile.w),dd);
   }
   peak=max(peak,activeWeight);
   m.wall+=wall*activeWeight;
   m.pane+=pane*activeWeight;
   m.optics+=flightTree[slot+3u]*activeWeight;
 }
 let removed=m.wall.w+m.pane.w;
 if removed>0. {
    m.weight=peak*removed/max(removed,1.-full+removed);
    m.wall/=removed;
    m.pane/=removed;
    m.optics/=removed;
 }
 return m;
}
// Keep the intended area when either half-width saturates at half a pitch.
fn a2_mask(w:vec2f,ratio:f32,panes:vec2f,aa:vec2f,fade:f32)->f32 {
 if ratio<=0. {return 0.;}
 if ratio>=1. {return 1.;}
 let x=clamp(sqrt(ratio*w.x/w.y),ratio,1.);
 let halfWidth=.5*vec2f(x,ratio/max(x,.00001));
 let band=1.-smoothstep(halfWidth-aa,halfWidth+aa,panes);
 return mix(band.x*band.y,ratio,fade);
}
fn a2_light(m:A2Material,p:vec3f,n:vec3f)->vec3f {
 let cosine=sat(abs(dot(normalize(p-g.eye.xyz-g.origin.xyz),n)));
 let fresnel=.055+.945*pow(1.-cosine,5.);
 let occupied=m.optics.x/max(m.pane.w,.0001);
 return vec3f(.63,.34,.14)*occupied*sq(1.-g.sun.w)*(1.-fresnel);
}
