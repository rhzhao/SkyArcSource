// Integrate in the aircraft frame. The opaque pass stops at the actual
// visible skin, the sky pass tests the back of the local bounding box.
fn condensate(p:vec3f)->f32 {
 let pulse=g.pulse;
 let z=p.z;let x=abs(p.x);let t=g.eye.w;
 let a=vec3f(p.xy,z-t*10.);
 let ripple=noise3(a*.53+pulse.w);
 let grit=noise3(a*1.39+ripple);
 let curl=noise3(a*3.81+grit);
 let vapor=(ripple-.5)*.61+(grit-.5)*.32+(curl-.5)*.18;
 var d=0.;
 if pulse.x+pulse.y>.005{
    // The lip sweeps aft, conforms to the broad lifting body, then peels
    // away in uneven lobes. Avoid a permanent solid cone at high Mach.
    let yy=p.y+(z-1.)*clamp(g.aero.y,-.28,.28);
    let theta=atan2(yy,p.x+.00001);
    let slip=clamp(g.aero.z,-.14,.14);
    let r=length(vec2f(p.x-z*slip,yy*1.18));
    let sweep=abs(cos(theta));
    let lobe=.41*cos(theta*3.+pulse.w+t*3.)+.23*sin(theta*7.-t*3.2);
    let advance=1.55*pulse.z-.68*pulse.x+.38*sin(t*9.+pulse.w);
    let front=-2.94+advance+r*(1.32-.38*sq(sweep))+lobe*(.48+pulse.z);
    let delta=z-front+vapor*(1.58+2.48*pulse.z);
    let rim=1.-smoothstep(5.6,8.36,r+vapor*2.5+lobe);
    let hole=smoothstep(.68,1.68,r);
    let inner=smoothstep(-.21,.38,delta)*(1.-smoothstep(.54,2.96+vapor,delta));
    let cut=smoothstep(-.26,.085,vapor+.132-pulse.z*(.4+.19*sin(6.*theta+z)));
    let cap=1.-smoothstep(7.4,11.6,z);
    d+=pulse.x*hole*rim*inner*cut*cap*(.48+vapor*.93);
    let plume=z-4.5-3.*pulse.z;
    let shell=abs(r-5.14-.38*plume-.83*pulse.z-1.6*vapor-lobe);
    d+=pulse.y*smoothstep(-2.,1.,plume)*(1.-smoothstep(1.,6.,plume))*(1.-smoothstep(.14,1.93,shell))*smoothstep(-.035,.29,vapor)*.35;
 }
 if g.aero.x>.006{
    let u=sat((x-1.15)/6.54);
    let lip=-4.6+u*6.92;
    let chord=(z-lip)/(7.87-6.41*u);
    let section=smoothstep(-.13,.17,chord)*(1.-smoothstep(.44,1.31,chord));
    let top=select(-1.,1.,g.engine.w>=0.);
    let surface_y=(.39-.59*u)+top*(.18+.48*section+vapor*.93);
    let layer=abs(p.y-surface_y);
    let span=smoothstep(.72,2.15,x)*(1.-smoothstep(6.43,7.74,x+vapor));
    d+=g.aero.x*section*span*(1.-smoothstep(.12,.81+vapor*.49,layer))*(.72+.86*vapor);
 }
 return max(0.,d);
}
struct MistPixel { @location(0) color:vec4f, @builtin(frag_depth) z:f32 }
fn mist_volume(rd:vec3f,stop:f32,px:vec2f)->MistPixel{
 let basis=transpose(g.body);
 let eye=(basis*vec4f(g.eye.xyz,0.)).xyz;
 let v=(basis*vec4f(rd,0.)).xyz;
 let inv=1./select(vec3f(.00001),v,abs(v)>vec3f(.00001));
 // Wing condensation is confined to a thin volume above the lifting
 // surfaces. Only the expanding shock and shed cloud need the large box.
 let wing_only=g.pulse.x+g.pulse.y<=.005;
 let lower=select(vec3f(-10.,-8.5,-6.3),vec3f(-8.51,-2.79,-5.65),wing_only);
 let upper=select(vec3f(10.,8.5,15.),vec3f(8.51,3.17,5.86),wing_only);
 let a=(lower-eye)*inv;
 let b=(upper-eye)*inv;
 let lo=min(a,b);let hi=max(a,b);
 let start=max(max(lo.x,lo.y),max(lo.z,0.));
 let end=min(min(hi.x,hi.y),min(hi.z,stop));
 if start>=end {return MistPixel(vec4f(0.),0.);}
 let steps=select(42,i32(clamp(ceil((end-start)*2.6),9.,38.)),wing_only);
 let dt=(end-start)/f32(steps);
 let offset=.18+.64*textureSampleLevel(noise_tex,repeat_samp,(floor(px)+.5)/256.,0.).r;
 var p=eye+v*(start+dt*offset);
 var remain=1.;var col=vec3f(0.);
 let glare=pow(sat(dot(rd,g.sun.xyz)),5.);
 for (var i=0;i<steps;i++){
    let d=condensate(p);
    if d>.003{
       let extinction=1.-exp(-d*dt*1.19);
       let light=sat(.39+p.y*.056+.52*glare+.14*(1.-d));
       let c=mix(vec3f(.32,.43,.59),vec3f(1.45,1.51,1.54)*sunColor(),light);
       col+=c*remain*extinction;
       remain*=1.-extinction;
    }
    p+=dt*v;
    if remain<.025{break;}
 }
 let clip=g.vp*vec4f(g.eye.xyz+rd*end,1.);
 return MistPixel(vec4f(col/max(.00001,1.-remain),1.-remain),sat(clip.z/clip.w));
}
@fragment fn mist_fs(input:Quad)->MistPixel{
 let fog=mist_volume(ray_direction(input.uv),1e4,input.clip.xy);
 if fog.color.a<.002 {discard;}
 return MistPixel(vec4f(tonemap(fog.color.rgb).rgb,fog.color.a),fog.z);
}
struct Eddy{
 @builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) gain:vec2f
}
@vertex fn eddy_vs(t:TrailIn,@builtin(vertex_index) idx:u32)->Eddy {
 let uv=corner(idx);
 let u=.5+.5*uv.x;
 let a=t.anchor.xyz;let b=t.track.xyz;
 let dir=normalize(b-a);
 let center=mix(a,b,u);
 let side=normalize(cross(dir,g.eye.xyz-center)+vec3f(1e-6));
 let width=mix(t.anchor.w,t.track.w,u);
 let p=center+side*uv.y*width+dir*uv.x*min(width*.46,length(b-a)*.21);
 return Eddy(g.vp*vec4f(p,1.),uv,vec2f(mix(t.flow.x,t.flow.y,u),mix(t.flow.z,t.flow.w,u)));
}
@fragment fn eddy_fs(s:Eddy)->@location(0) vec4f{
 let n=noise(vec2f(s.gain.y*.72,s.uv.y*1.3+g.eye.w));
 let edge=abs(s.uv.y+.21*(n-.5));
 let depth=exp(-4.3*edge*edge)*(1.-smoothstep(.57,1.,abs(s.uv.x))*.58);
 let light=mix(vec3f(.66,.78,.86),sunColor()*1.18,.5+.35*n);
 return vec4f(light,sat(s.gain.x*depth*(.62+.59*n)));
}
