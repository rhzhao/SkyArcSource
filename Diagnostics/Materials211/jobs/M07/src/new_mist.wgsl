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
 let night=at_night();
 var remain=1.;var col=vec3f(0.);
 let f=vapour_frame();
 // With no wing lift and no shock every sample is exactly zero.
 if f.live {
 let steps=select(42,i32(clamp(ceil((end-start)*2.6),9.,38.)),wing_only);
 let dt=(end-start)/f32(steps);
 let offset=.18+.64*textureSampleLevel(noise_tex,repeat_samp,(floor(px)+.5)/256.,0.).r;
 var p=eye+v*(start+dt*offset);
 let to_sun=(basis*vec4f(g.sun.xyz,0.)).xyz;
 // Twilight: no solar glare or rim. The vapour stays visible, lit by the
 // twilight sky through horizon() instead of the zero sun colour.
 let dim=no_direct_sun() && !night;
 var glare=0.;var sun=vec3f(0.);
 if dim {sun=horizon()*2.;} else {glare=pow(sat(dot(rd,g.sun.xyz)),5.);sun=sunColor();}
 let moist=1.+.127*g.climate.x;
 let glow=.42*glare;
 let bright=vec3f(1.37,1.45,1.52)*sun;
 let rim=sun*(.24+.37*glare);
 for (var i=0;i<steps;i++){
    let d=condensate_at(p,f);
    if d>.003{
       // Rim scatter follows the actual direction of the sun. Dense
       // pockets under a lifting surface dim before the thin outer strands.

       let extinction=1.-exp(-d*dt*1.15*moist);
       if !night {
       var face=0.;
       if !dim {face=dot(normalize(vec3f(p.xy,.34)),to_sun);}
       let silhouette=smoothstep(.04,.31,d)*(1.-smoothstep(.32,.79,d));
       let selfShade=select(0.,.105*sat(d)*sat(1.2-p.y*.53),wing_only);
       let light=sat(.36+p.y*.043+glow+.197*(1.-d)+.162*face-selfShade);
       let c=mix(vec3f(.261,.343,.46),bright,light)
           +rim*silhouette*sat(face);
       col+=c*remain*extinction;
       }
       remain*=1.-extinction;
    }
    p+=dt*v;
    if remain<.025{break;}
 }
 }
 let clip=g.vp*vec4f(g.eye.xyz+rd*end,1.);
 return MistPixel(vec4f(select(col/max(.00001,1.-remain),NIGHT_CLOUD*(.85+.45*remain),night),1.-remain),sat(clip.z/clip.w));
}
