// Integrate in the aircraft frame. The opaque pass stops at the actual
// visible skin, the sky pass tests the back of the local bounding box.
// M07: everything that depends only on the frame uniforms is folded once
// per ray into Vapour. Supports, thresholds, the welded-pulse box, octave
// weights, step counts and every phase keep their original values.
struct Vapour {
 pulse:vec4f, t:f32, drift:f32,
 live:bool, shock:bool, wake_on:bool, cone_on:bool, wing_on:bool,
 wing:f32, top:f32, tilt:f32, slip:f32, skew:f32, sweep_t:f32,
 chord_hi:f32, base_lo:f32, base_hi:f32,
 fan_lo:f32, fan_hi:f32, lift0:f32,
 pz3:f32, pz83:f32,
 advance:f32, pad:f32, front0:f32, lobe_gain:f32, smear:f32,
 c1:f32, s1:f32, c2:f32, s2:f32,
}
fn vapour_frame()->Vapour {
 let pulse=g.pulse;let t=g.eye.w;
 let wing=sat(g.aero.x);
 let shock=pulse.x+pulse.y>.005;
 let advance=1.55*pulse.z-.68*pulse.x+.38*sin(t*9.+pulse.w);
 let phi1=pulse.w+t*3.;let phi2=t*3.2;
 return Vapour(pulse,t,t*10.,
   wing>.006 || shock,shock,shock && pulse.y>0.,shock && pulse.x>0.,wing>.006,
   wing,select(-1.,1.,g.engine.w>=0.),clamp(g.aero.y,-.28,.28),clamp(g.aero.z,-.14,.14),
   clamp(g.aero.z*1.4+g.controls.y*.17,-.26,.26),t*5.7,
   .632+.57*wing,-.59-.81*wing,.89+2.12*wing,
   .22+.19*wing,.5+.57*wing,.146+.09*wing,
   3.*pulse.z,.83*pulse.z,
   advance,.64*(.48+pulse.z)+.555*(1.58+2.48*pulse.z),-2.94+advance,.48+pulse.z,1.58+2.48*pulse.z,
   cos(phi1),sin(phi1),cos(phi2),sin(phi2));
}
fn condensate_at(p:vec3f,f:Vapour)->f32 {
 let pulse=f.pulse;
 let z=p.z;let x=abs(p.x);let t=f.t;
 let u=sat((x-1.15)/6.54);
 let lip=-4.6+u*6.92;
 let chord=(z-lip)/(7.87-6.41*u);
 // The octave weights bound |vapor| by (.61+.32+.18)/2 = .555.
 // Test the supports BEFORE the dependent noise reads and the angular lobes.
 // Without a shock, the welded-pulse box only adds chord >= -.13 to the
 // wing support (its x and upper chord limits are already looser).
 let wing=f.wing;
 let base=(p.y-(.39-.59*u))*f.top;
 let wingHere=f.wing_on && x>1.03 && x<8.21 && chord> -.35 && chord<f.chord_hi
             && base>f.base_lo && base<f.base_hi && (f.shock || !(chord< -.13));
 let yy=p.y+(z-1.)*f.tilt;
 let r=length(vec2f(p.x-z*f.slip,yy*1.18));
 let plume=z-4.5-f.pz3;
 let ring=r-5.14-.38*plume-f.pz83;
 let wake=f.wake_on && plume> -2.01 && plume<6.01 && abs(ring)<3.47;
 // The angle term in front lies between .94*r and 1.32*r, and
 // |lobe| <= .64. The remaining offsets depend only on the frame.
 let dz=z+2.94-f.advance;
 let cone=f.cone_on && z<11.61 && r>.67 && r<10.40 &&
          dz>.94*r-f.pad-.22 && dz<1.32*r+f.pad+2.42;
 if !wingHere && !wake && !cone {return 0.;}
 let a=vec3f(p.xy,z-f.drift);
 let ripple=noise3(a*.53+pulse.w);
 let grit=noise3(a*1.39+ripple);
 let curl=noise3(a*3.81+grit);
 let vapor=(ripple-.5)*.61+(grit-.5)*.32+(curl-.5)*.18;
 var d=0.;
 if wake || cone {
    // The lip sweeps aft, conforms to the broad lifting body, then peels
    // away in uneven lobes. Avoid a permanent solid cone at high Mach.
/*M07_ANGLE*/
    if cone {
    let front=f.front0+r*(1.32-.38*sweep2)+lobe*f.lobe_gain;
    let delta=z-front+vapor*f.smear;
    let rim=1.-smoothstep(5.6,8.36,r+vapor*2.5+lobe);
    let hole=smoothstep(.68,1.68,r);
    let inner=smoothstep(-.21,.38,delta)*(1.-smoothstep(.54,2.96+vapor,delta));
    let cut=smoothstep(-.26,.085,vapor+.132-pulse.z*(.4+.19*/*M07_SIX*/));
    let cap=1.-smoothstep(7.4,11.6,z);
    d+=pulse.x*hole*rim*inner*cut*cap*(.48+vapor*.93);
    }
    if wake {
    let shell=abs(ring-1.6*vapor-lobe);
    d+=pulse.y*smoothstep(-2.,1.,plume)*(1.-smoothstep(1.,6.,plume))*(1.-smoothstep(.14,1.93,shell))*smoothstep(-.035,.29,vapor)*.35;
    }
 }
 if wingHere{

    // Two shoulder arches open into short, swept fans. The lateral
    // displacement separates left and right without moving the solid wing.
    let side=select(-1.,1.,p.x>0.);
    let phase=side*1.73+z*1.29-f.sweep_t;
    let wave=sin(phase);
    let skew=side*f.skew;
    let q=chord+.035*wave+vapor*.17;
    let span=smoothstep(1.04,1.97,x)*(1.-smoothstep(5.33,7.73,x+vapor*.84));
    let fan=smoothstep(-.067,.125,q)*(1.-smoothstep(f.fan_lo,f.fan_hi,q));
    let rise=smoothstep(-.03,.35,q);
    let dx=x-(2.12+1.55*rise+.38*q+skew);
    let arch=exp(-.43*dx*dx);
    let thickness=.14+(.33+.57*arch)*wing;
    let lift=f.lift0+rise*wing*(.29+.84*arch);
    let center=lift+vapor*(.21+.69*rise)+.092*wave*rise;
    let falloff=1.-smoothstep(.057,thickness,abs(base-center));
    let fringe=smoothstep(-.15,.17,vapor+.19-.42*q+.17*arch-.095*u);
    let striae=.5+.5*cos((base-lift)*6.+u*8.+vapor*5.);
    let ridge=(1.-smoothstep(.045,.36,abs(base-.22-.19*rise)))*(1.-smoothstep(.07,.31,abs(q-.1)));
    d+=wing*span*(1.+skew)*(fan*falloff*(.12+1.51*fringe+vapor+.15*striae)+.53*ridge);
 }
 return max(0.,d);
}
fn condensate(p:vec3f)->f32 {return condensate_at(p,vapour_frame());}
