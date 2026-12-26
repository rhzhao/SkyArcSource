// Mac Dev Arc07. The emitter supplies centreline knots at 120 Hz, widths
// and the actual path distances in flow.zw. No persistence across views.
struct Eddy {
 @builtin(position) pos:vec4f, @location(0) uv:vec2f, @location(1) gain:vec2f,
 @location(2) @interpolate(flat) support:vec4f,
}
@vertex fn eddy_vs(t:TrailIn,@builtin(vertex_index) idx:u32)->Eddy {
 let uv=corner(idx);
 let u=.5+.5*uv.x;
 let a=t.anchor.xyz;let b=t.track.xyz;
 let dir=normalize(b-a);
 let center=mix(a,b,u);
 let side=normalize(cross(dir,g.eye.xyz-center)+vec3f(1e-6));
 let width=mix(t.anchor.w,t.track.w,u);
 let span=length(b-a);
 var p=center+side*uv.y*width+dir*uv.x*min(width*.46,span*.21);
 var support=vec4f(0.);
 if g.seat.z>= -5. {
    let mid=.5*(a+b);
    let view=g.eye.xyz-mid;
    let range2=dot(view,view);
    let local=1.-smoothstep(576.,1600.,range2);
    if local>0. {
       let radius=.5*(t.anchor.w+t.track.w);
       // Preserve both actual centreline endpoints even for growing widths.
       let ext=min(.46*vec2f(t.anchor.w,t.track.w),vec2f(.21*span));
       let joint=1.-2.*min(ext.x,ext.y)/(span+ext.x+ext.y);
       support=vec4f(local,joint,0.,.5*(t.flow.z+t.flow.w));
       // Rapidly flaring roots (.039 m/m) and shed wakes (.022) retain
       // the original four vertices. Dry tip slopes are .008 and .009.
       let step_m=t.flow.z-t.flow.w;
       let flare=abs(t.track.w-t.anchor.w)/max(.01,step_m);
       let thin=smoothstep(.08,.24,step_m)*(1.-smoothstep(.010,.019,flare))*(1.-smoothstep(.30,.50,radius));
       if thin>0. && range2>1e-8 {
          // Bound both the existing quad and its replacement, before
          // blending. The old near cut stays on the old fragment path.
          let reach=max(1.415*radius,.5*span+max(ext.x,ext.y)+max(t.anchor.w,t.track.w));
          let z=(g.vp*vec4f(mid,1.)).w;
          let near=g.vp[3].z;
          let clear=smoothstep(1.02*near,1.45*near,z-reach);
          let fade=smoothstep(1.02*near,near+2.35*span,z);
          // Keep the current Arc07 emitter fixed and ease in on old knots.
          let body=(transpose(g.body)*vec4f(a,0.)).xyz;
          let gap=length(vec3f(abs(body.x)-7.38,body.y+.25,body.z-3.49));
          let attach=smoothstep(.10,4.4,gap);
          let ray=view*inverseSqrt(range2);
          let raw=cross(dir,ray);
          let sine=length(raw);
          // Smooth the local helical tangent with the aircraft's travel
          // axis. Never widen a transverse or well-resolved strip.
          let mean=mix(sine,length(cross(g.direction.xyz,ray)),.55);
          let facing=(1.-smoothstep(.23,.75,mean))*(1.-smoothstep(.62,.92,sine));
          let aspect=span*sine/(2.*radius);
          let weight=local*thin*clear*fade*attach*facing*(1.-smoothstep(.10,1.,aspect));
          if weight>0. {
             let ref_axis=select(vec3f(0.,1.,0.),vec3f(1.,0.,0.),abs(ray.y)>.9);
             let normal=normalize(select(cross(ref_axis,ray),raw,dot(raw,raw)>1e-10));
             let across=cross(ray,normal);
             let disc=mid+radius*(across*uv.x+normal*uv.y);
             p=mix(p,disc,weight);
             support.z=weight;
          }
       }
    }
 }
 let gain=mix(t.flow.x,t.flow.y,mix(u,.5,support.z));
 return Eddy(g.vp*vec4f(p,1.),uv,vec2f(gain,mix(t.flow.z,t.flow.w,u)),support);
}
@fragment fn eddy_fs(s:Eddy)->@location(0) vec4f{
 // The strip keeps its original noise and roll coordinates at every weight.
 var n=noise(vec2f(s.gain.y*.72,s.uv.y*1.3+g.eye.w));
 let edge=abs(s.uv.y+.21*(n-.5));
 let roll=s.gain.y*1.17-g.eye.w*3.2;
 let curl=.49*sin(roll+2.68*n);
 let braid=exp(-31.*sq(s.uv.y-curl));
 let shear=exp(-16.*sq(s.uv.y+.64*curl));
 var depth=(.70*exp(-4.3*edge*edge)+.27*braid+.16*shear)*(1.-smoothstep(.57,1.,abs(s.uv.x))*.58);
 if s.support.x>0. {
    let seal=(1.-smoothstep(s.support.y,1.,abs(s.uv.x)))*(1.-smoothstep(.62,1.,abs(s.uv.y)));
    depth*=mix(1.,seal,s.support.x);
    if s.support.z>0. {
       // Isotropic disc with the same on-axis braid and shear amplitudes.
       // Blend responses, never drag texture coordinates between knots.
       let rr=dot(s.uv,s.uv);
       let nc=noise(vec2f(s.support.w*.72,g.eye.w+rr*1.3));
       let c=.49*sin(s.support.w*1.17-g.eye.w*3.2+2.68*nc);
       let core=.70*exp(-4.3*sq(.21*(nc-.5)))+.27*exp(-31.*sq(c))+.16*exp(-16.*sq(.64*c));
       depth=mix(depth,core*exp(-4.3*rr)*(1.-smoothstep(.49,1.,rr)),s.support.z);
       n=mix(n,mix(.5,nc,.55),s.support.z);
    }
 }
 if g.seat.z>= -5. {
    depth*=1.-smoothstep(.25,.98,s.pos.z);
 }
 let light=mix(vec3f(.66,.78,.86),select(sunColor()*1.18,horizon()*2.,no_direct_sun() && !at_night()),.5+.35*n);
 return vec4f(select(light,tonemap(NIGHT_CLOUD*(1.+.5*n)).rgb,at_night()),sat(s.gain.x*depth*(.62+.59*n)));
}
