// Ordinary panes only. No image-space samples or history. pane = world area
// in (tangent, Y), glazing fill, film share, effective angular roughness.
// A projected parallelogram has local screen area
// |det(VP.xyw)| * |dot(view, normal)| / clip.w^3 * viewport_area/4.
// Dividing by length(n.xz) accounts for a tilted wall's vertical foreshortening.
// The determinant also covers off-axis lenses, aspect ratio and camera roll.
fn f1_filter(p:vec3f,n:vec3f,ray:vec3f,dist:f32,fade:f32,pane:vec4f)->f32{
 if !F1_FILTER || dist<=480. || ray.y>= -.025 || pane.y>=.56 || pane.x<=0. || pane.w<=.051 {return 0.;}
 let view=p-g.origin.xyz-g.eye.xyz;
 let nv=abs(dot(view,n));
 let facing=nv/dist;
 let m=transpose(g.vp);
 let z=dot(m[3],vec4f(p-g.origin.xyz,1.));
 let jac=abs(dot(cross(m[0].xyz,m[1].xyz),m[3].xyz));
 let tilt=length(n.xz);
 if !(z>1. && jac>0. && tilt>.7 && facing>.22 && all(g.size.xy>vec2f(0.))) {return 0.;}
 let area=.25*g.size.x*g.size.y*jac*pane.x*nv/(z*z*z*tilt);
 let visible=fade*pane.z;
 // Gentle transitions in scale, view, material and contribution. Grazing
 // rows can form one mirror even when each individual pane is very small.
 let footprint=1.-smoothstep(1.7,5.6,area);
 let isolated=1.-smoothstep(.42,.56,pane.y);
 let viewGate=smoothstep(.22,.47,facing)*smoothstep(.025,.11,-ray.y);
 let surface=smoothstep(.051,.072,pane.w)*(1.-smoothstep(.18,.35,visible));
 return footprint*isolated*viewGate*surface*smoothstep(480.,800.,dist);
}

// Exactly the existing distance haze and long-range fade at the *actual* hit.
fn f1_ground(h:f32,shade:vec3f)->Bounce{
 let haze=exp(-h*(.000092+.00024*g.climate.x));
 return Bounce(h,mix(horizon(),shade,haze),1.-smoothstep(8200.,12600.,h));
}
fn f1_paving(h:vec3f,sun:f32,coarse:f32)->vec3f{
 // Keep low-frequency world-space variation, fade just the finer octave.
 var detail=.5;
 if coarse<1. {detail=mix(noise(h.xz*.09),.5,coarse);}
 let block=noise(h.xz*.013)+.38*detail;
 let paving=mix(vec3f(.071,.117,.104),vec3f(.262,.269,.271),smoothstep(.24,.66,block));
 return paving*(.31+.61*sun);
}

// Deferred lighting: launch the full original city query even for the
// smallest panes. A nearer terrain hit can make building_light dead. The
// terrain refinement accepts only hi<best.d, so ties retain the city.
fn f1_reflection(p:vec3f,n:vec3f,ray:vec3f,fp:f32,background:vec3f,pane:vec4f)->vec3f{
 let dist=length(p-g.origin.xyz-g.eye.xyz);
 if g.optics.x<.5 || g.origin.w>.5 || dist>=3200. {return background;}
 if g.canopy_origin.z>.5 || g.flap.w>.5 || g.seat.z< -5. || !(pane.x>0. && pane.y>0. && pane.y<.56 && pane.z>=0. && pane.w>=0.) {
    return city_reflection(p,n,ray,fp,background);
 }
 /*F261_COUNT(0)*/
 if pane.z==0. { /*F261_COUNT(7)*/ return background; }
 let fade=1.-smoothstep(2350.,3200.,dist);
 let coarse=f1_filter(p,n,ray,dist,fade,pane);
 if coarse>0. { /*F261_COUNT(1)*/ }
 if coarse>=1. { /*F261_COUNT(2)*/ }
 let o=p+select(-n,n,dot(n,ray)>0.)*.11;
 let reach=mix(500.,1100.,1.-smoothstep(650.,2450.,dist));
 var hit=flying(o,ray,Bounce(12600.,vec3f(0.),0.));
 let limit=min(reach,hit.d);
 let b=city_ray(o,ray,limit);
 if b.d<limit {
    /*F261_COUNT(3)*/
    hit=Bounce(b.d,vec3f(0.),1.-smoothstep(.80*reach,reach,b.d));
 }
 let nearest=hit.d;
 hit=f1_relief(o,ray,hit,false,coarse);
 if hit.d<nearest {
    /*F261_COUNT(4)*/
 }else if b.d<limit {
    /*F261_COUNT(5)*/
    hit.rgb=f1_building(o,ray,b,fp,dist,coarse);
 }
 let extinction=select(.000035,3.912/max(1.,g.atmosphere.x),g.atmosphere.x>0.);
 hit.weight*=exp(-hit.d*extinction);
 return mix(background,hit.rgb,hit.weight*fade);
}
