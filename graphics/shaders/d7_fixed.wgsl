const D7_NEAR:bool=true;
const D7_CAP:bool=true;
const D7_ROUND:bool=true;
// D7. Historical condensation only. The source selector supplies three constants.
struct Eddy {
 @builtin(position) pos:vec4f, @location(0) uv:vec2f, @location(1) gain:vec2f,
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
 var p=center+side*uv.y*width+dir*uv.x*min(width*.46,length(b-a)*.21);
 var support=vec3f(0.);
 if D7_CAP && g.seat.z>= -5. {
    let mid=.5*(a+b);
    let view=g.eye.xyz-mid;
    let range2=dot(view,view);
    let local=1.-smoothstep(576.,1600.,range2);
    if local>0. {
       let span=length(b-a);
       let radius=.5*(t.anchor.w+t.track.w);
       // The legacy ends extend by e beyond the centreline endpoints.
       // Begin the second taper inside this overlap, keeping the joint alive.
       let e=min(.46*radius,.21*span);
       support=vec3f(local,span/(span+2.*e),0.);
       // Optional second experiment. For a nearly axial segment only, turn
       // the thin sheet continuously into its circular cross-section.
       if D7_ROUND && range2>4. {
          let ray=view*inverseSqrt(range2);
          let raw=cross(dir,ray);
          // R2: a broad side-on strip can have a small projected ratio.
          // Require near-axial alignment in addition to foreshortening.
          let sin_view=length(raw);
          let axial=1.-smoothstep(.20,.50,sin_view);
          let aspect=span*sin_view/(2.*radius);
          let weight=local*axial*smoothstep(4.,16.,range2)*(1.-smoothstep(.08,1.20,aspect));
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
 let along=mix(u,.5,support.z);
 return Eddy(g.vp*vec4f(p,1.),uv,vec2f(mix(t.flow.x,t.flow.y,along),mix(t.flow.z,t.flow.w,along)),support);
}
@fragment fn eddy_fs(s:Eddy)->@location(0) vec4f{
 let n=noise(vec2f(s.gain.y*.72,s.uv.y*1.3*(1.-s.support.z)+g.eye.w));
 let edge=abs(s.uv.y+.21*(n-.5));
 let roll=s.gain.y*1.17-g.eye.w*3.2;
 let curl=.49*sin(roll+2.68*n);
 let braid=exp(-31.*sq(s.uv.y-curl));
 let shear=exp(-16.*sq(s.uv.y+.64*curl));
 var depth=(.70*exp(-4.3*edge*edge)+.27*braid+.16*shear)*(1.-smoothstep(.57,1.,abs(s.uv.x))*.58);
 if D7_CAP && s.support.x>0. {
    let seal=(1.-smoothstep(s.support.y,1.,abs(s.uv.x)))*(1.-smoothstep(.62,1.,abs(s.uv.y)));
    depth*=mix(1.,seal,s.support.x);
    if D7_ROUND && s.support.z>0. {
       let rr=dot(s.uv,s.uv);
       depth=mix(depth,.70*exp(-4.3*rr)*(1.-smoothstep(.49,1.,rr)),s.support.z);
    }
 }
 // Infinite reverse-Z. The camera plane is z=1, four near distances z=.25.
 // Only the true fragment depth can seal a clipped triangle's new edge.
 if D7_NEAR && g.seat.z>= -5. {
    depth*=1.-smoothstep(.25,.98,s.pos.z);
 }
 let light=mix(vec3f(.66,.78,.86),select(sunColor()*1.18,horizon()*2.,no_direct_sun() && !at_night()),.5+.35*n);
 return vec4f(select(light,tonemap(NIGHT_CLOUD*(1.+.5*n)).rgb,at_night()),sat(s.gain.x*depth*(.62+.59*n)));
}
