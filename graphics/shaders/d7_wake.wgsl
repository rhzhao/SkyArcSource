// D7_REACH_9
// Mac Dev Arc07. No history buffer. Each instance describes one 120 Hz
// centreline segment, two widths and its measured path distances.
struct Eddy {
 @builtin(position) pos:vec4f, @location(0) uv:vec2f, @location(1) gain:vec3f,
 @location(2) @interpolate(flat) support:vec3f,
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
 var support=vec3f(0.);
 var source_w=0.;
 if g.seat.z>= -5. {
    let mid=.5*(a+b);
    let view=g.eye.xyz-mid;
    let range2=dot(view,view);
    let local=1.-smoothstep(576.,1600.,range2);
    if local>0. {
       let radius=.5*(t.anchor.w+t.track.w);
       let ext=min(.46*vec2f(t.anchor.w,t.track.w),vec2f(.21*span));
       // Keep both original knots within the flat part of the strip seal.
       let joint=1.-2.*min(ext.x,ext.y)/(span+ext.x+ext.y);
       support=vec3f(local,joint,0.);
       let step_m=t.flow.z-t.flow.w;
       let flare=abs(t.track.w-t.anchor.w)/max(.01,step_m);
       let thin=smoothstep(.08,.24,step_m)*(1.-smoothstep(.010,.019,flare))*(1.-smoothstep(.30,.50,radius));
       if thin>0. {
          // Distance from the live emitter, independent of old segment speeds.
          let body=(transpose(g.body)*vec4f(a,0.)).xyz;
          let gap=length(vec3f(abs(body.x)-7.38,body.y+.25,body.z-3.49));
          let attach=smoothstep(.10,16.60,gap);
          let range_m=max(1e-4,sqrt(range2));
          let ray=select(dir,view/range_m,range2>1e-8);
          let raw=cross(dir,ray);
          let sine=length(raw);
          let mean=mix(sine,length(cross(g.direction.xyz,ray)),.55);
          // The point sightline becomes singular inside a segment. Average
          // its conditioning over 1.5 segment lengths for the blend alone.
          let scale=range_m*inverseSqrt(range2+2.25*span*span);
          let facing=(1.-smoothstep(.23,.75,scale*mean))*(1.-smoothstep(.62,.92,min(1.,2.*scale)*sine));
          let aspect=span*sine/(2.*radius);
          let weight=local*thin*attach*facing*(1.-smoothstep(.10,1.,scale*aspect));
          if weight>0. {
             // The transverse axis must agree with the source strip even
             // when a sightline almost coincides with the segment.
             let ref_axis=select(vec3f(0.,1.,0.),vec3f(1.,0.,0.),abs(ray.y)>.9);
             let lateral=side-ray*dot(side,ray);
             let fallback=select(cross(ref_axis,ray),lateral,dot(lateral,lateral)>1e-10);
             let basis=normalize(select(fallback,raw,dot(raw,raw)>1e-10));
             let normal=select(basis,-basis,dot(basis,side)<0.);
             let across=cross(ray,basis);
             // Carry real longitudinal depth through close passes. Project
             // each end separately, then preserve the far knot's material
             // depth. Within the near distance both ends follow the strip.
             let h=.5*span*dot(dir,ray)*uv.x;
             let near=g.vp[3].z;
             let close=1.-smoothstep(near,2.*near,range_m);
             let hold=max(close,smoothstep(.15,.50,abs(h)/range_m));
             let project=1.+(1.-hold)*h/max(near,range_m-h);
             let size=aspect/joint;
             let stretch=mix(max(1.,size*project),size,select(close,hold,h<0.));
             let disc=mid+ray*(hold*h/joint)+radius*(across*(uv.x*stretch)+normal*uv.y);
             source_w=(g.vp*vec4f(p,1.)).w;
             p=mix(p,disc,weight);
             support.z=weight;
          }
       }
    }
 }
 let gain=mix(t.flow.x,t.flow.y,mix(u,.5,support.z));
 return Eddy(g.vp*vec4f(p,1.),uv,vec3f(gain,mix(t.flow.z,t.flow.w,u),source_w),support);
}
@fragment fn eddy_fs(s:Eddy)->@location(0) vec4f{
 var n=noise(vec2f(s.gain.y*.72,s.uv.y*1.3+g.eye.w));
 let edge=abs(s.uv.y+.21*(n-.5));
 let roll=s.gain.y*1.17-g.eye.w*3.2;
 let curl=.49*sin(roll+2.68*n);
 let braid=exp(-31.*sq(s.uv.y-curl));
 let shear=exp(-16.*sq(s.uv.y+.64*curl));
 var depth=(.70*exp(-4.3*edge*edge)+.27*braid+.16*shear)*(1.-smoothstep(.57,1.,abs(s.uv.x))*.58);
 var reverse_z=s.pos.z;
 if s.support.x>0. {
    let seal=(1.-smoothstep(s.support.y,1.,abs(s.uv.x)))*(1.-smoothstep(.62,1.,abs(s.uv.y)));
    depth*=mix(1.,seal,s.support.x);
    if s.support.z>0. {
       // Match the full transverse Gaussian integrals, independent of
       // translated roll centres. Keep texture and gain on the strip.
       let rr=dot(s.uv,s.uv);
       let core=.70+.27*sqrt(4.3/31.)+.16*sqrt(4.3/16.);
       depth=mix(depth,core*exp(-4.3*rr)*(1.-smoothstep(.49,1.,rr)),s.support.z);
       n=mix(n,.5,s.support.z);
       // At the same material coordinate the original and displaced
       // triangles must both survive the reverse-Z near fade.
       reverse_z=max(reverse_z,g.vp[3].z/max(s.gain.z,1e-5));
    }
 }
 if g.seat.z>= -5. {
    depth*=1.-smoothstep(.25,.98,reverse_z);
 }
 let light=mix(vec3f(.66,.78,.86),select(sunColor()*1.18,horizon()*2.,no_direct_sun() && !at_night()),.5+.35*n);
 return vec4f(select(light,tonemap(NIGHT_CLOUD*(1.+.5*n)).rgb,at_night()),sat(s.gain.x*depth*(.62+.59*n)));
}
