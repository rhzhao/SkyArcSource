fn articulate(v:MeshIn)->Surface{
 var p=v.p;var n=v.n;
 let w=abs(p.x);let sign_x=sign(p.x);
 if v.part>=3.{
   let i=u32((v.part-3.)/2.);
   let side=select(select(1.,-1.,i==1u),0.,i==0u);
   let pivot=vec3f(side*1.7,-.27,select(1.02,-5.13,i==0u));
   let fold=1.-smoothstep(.015,.985,g.controls.w);
   let stroke=g.gear[i]+.213*fold*fold-select(.0,.10,i==0u);
   let len=select(1.33,1.43,i==0u);
   p-=pivot;
   if (u32(v.part)-3u)%2u==1u{
     let a=-g.gear.w/select(.4,.3,i==0u);
     let v2=rotate(p.yz+vec2f(len,0.),a);
     p=vec3f(p.x,v2.x-len+stroke,v2.y);n=vec3f(n.x,rotate(n.yz,a));
   }else{p.y*=1.-stroke/len;}
   if i==0u{
      p=vec3f(p.x,rotate(p.yz,1.74*fold));n=vec3f(n.x,rotate(n.yz,1.74*fold));
   }else{
      p=vec3f(rotate(p.xy,-side*1.89*fold),p.z);n=vec3f(rotate(n.xy,-side*1.89*fold),n.z);
   }
   p+=pivot;p.y+=select(.087,.204,i==0u)*fold;
 }else if w>2.23&&abs(p.y)<.4 {
   let edge=4.52-(w-1.33)*.17;let tail=p.z>edge+.15;
   let hinge=select(edge-(1.-.112*(w-1.3))*1.97,5.3+(w-1.3)*.352,tail);
   if p.z>hinge{
     let a=smoothstep(2.23,2.86,w)*select(.16*sign_x*g.controls.y-.082*g.controls.z,g.controls.x*.19,tail);
     p.y+=(p.z-hinge)*a;n.z-=a*n.y;
   }
 }
 let l=(g.body*vec4f(p,1.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,v.c,p,v.part);
}
@vertex fn air_vs(v:MeshIn)->Surface{return articulate(v);}
@vertex fn shadow_vs(v:MeshIn)->@builtin(position) vec4f{return g.light*vec4f(articulate(v).p,1.);}
fn band(x:f32,w:f32,aa:f32)->f32{return 1.-smoothstep(w,w+aa,abs(fract(x+.5)-.5));}
fn brdf(n:vec3f,v:vec3f,l:vec3f,rough:f32,f0:vec3f)->vec3f{
 let h=normalize(v+l);let nh=sat(dot(n,h));let nv=max(.001,dot(n,v));let nl=max(.001,dot(n,l));
 let a2=sq(rough*rough);let k=sq(rough+1.)*.125;
 let d=a2/(PI*sq(nh*nh*(a2-1.)+1.));
 let f=f0+(1.-f0)*pow(1.-sat(dot(v,h)),5.);
 return f*d/(4.*mix(nv,1.,k)*mix(nl,1.,k));
}
@fragment fn air_fs(s:Surface)->@location(0) vec4f{
 let p=s.local;let x=abs(p.x);let z=p.z;
 let v=normalize(g.eye.xyz-s.p);
 let normal=select(normalize(cross(dpdx(s.p),dpdy(s.p))),normalize(s.n),length(s.n)>.1);
 let n=select(-normal,normal,dot(normal,v)>0.);
 let l=g.sun.xyz;let nl=sat(dot(n,l));
 let vis=shadow(s.p+n*.014,.00014);
 let r=reflect(-v,n);let nv=sat(dot(n,v));
 let metal=select(0.,.76,abs(s.paint.w-2.)<.4);
 let glass=s.part==2.;
 var c=pow(max(s.paint.rgb,vec3f(.001)),vec3f(1.78));
 let uv=vec2f(x*1.87+p.y*.24,z*.82-.25*x);
 let aa=max(vec2f(.001),fwidth(uv));
 let detail=1.-smoothstep(.044,.19,max(aa.x,aa.y));
 let seam=max(band(uv.x,.0024,aa.x),band(uv.y,.0033,aa.y));
 let rivets=band(uv.x-.021,.006,aa.x)*band(uv.y*8.,.064,aa.y*8.);
 let grain=noise(floor(uv)*.41);
 if s.part==0.&&s.paint.w<2.5{
   let bright=c.r>.25&&c.b>.2;
   if bright&&p.y<.44&&x>2.15{
      let stripe=z-1.62-(x-4.)*.635;
      if abs(stripe)<.47{c=vec3f(.012,.041,.085);}
      if abs(stripe-.065)<.085||abs(stripe-.68)<.048||x>7.63{c=vec3f(.973,.236,.015);}
   }
   if p.y>.84&&x>1.6{
      let stripe=p.y+.206*z;
      if stripe>2.48{c=vec3f(.012,.032,.069);}
      if abs(stripe-3.74)<.163||p.y>3.13{c=vec3f(1.,.28,.018);}
      if abs(stripe-3.48)<.044{c=vec3f(.92,.89,.84);}
   }
   c*=1.+.055*(grain-.5)-(.32*seam+.48*rivets)*detail;
 }
 let rough=select(.275+metal*.115+.082*grain,.143,glass);
 var env=mix(vec3f(.035,.112,.142),skyBase(r),smoothstep(-.08,.09,r.y));
 env+=smoothstep(.4,.8,fbm(r.xz*3.+r.y*4.))*sat(r.y*12.)*.36;
 let f0=mix(vec3f(.047),c,metal);
 let fs=f0+(1.-f0)*pow(1.-nv,5.);
 var color=c*((.095+.27*sat(n.y*.57+.5))*vec3f(.74,.87,1.)+sunColor()*nl*vis*.96)*(1.-metal*.65);
 color+=env*fs*(.88-.22*rough);
 color+=min(brdf(n,v,l,rough,f0),vec3f(4.))*sunColor()*nl*vis*1.96;
 if glass{
   let tint=mix(vec3f(.009,.026,.045),vec3f(.126,.086,.044),pow(1.-nv,1.6));
   color=tint+env*(.13+.26*pow(1.-nv,2.))+vec3f(.95,.56,.22)*pow(sat(dot(r,l)),356.);
 }
 if abs(s.paint.w-4.)<.2||abs(s.paint.w-6.)<.2{color+=c*(2.+3.*pow(max(0.,sin(g.eye.w*6.28)),20.));}
 if z>6.41&&abs(x-1.)<.635&&length(vec2f(x-1.,p.y*1.25))<.64{
   let k=g.power.y*.23+g.power.z*2.4;
   color+=vec3f(1.,.239,.038)*k*(.65+.35*sin(z*73.+g.eye.w*31.));
 }
 if max(g.aero.x,max(g.pulse.x,g.pulse.y))>.007 {
   let mist=mist_volume(-v,length(g.eye.xyz-s.p),s.clip.xy);
   color=mix(color,mist.color.rgb,mist.color.a);
 }
 // Do not let the exterior opaque hood/seat intersect the pilot's eyes.
 // Reflections still use the complete aircraft.
 if g.seat.w>.5 && g.origin.w<.5 && (glass || (x<1.12 && z> -5.73 && z< -1.43)) {discard;}
 return tonemap(color);
}

// Draw the outside canopy after the opaque seat and painted skin. Mirror and
// shadow passes keep their lightweight closed proxy to avoid reflection holes.
@fragment fn canopy_fs(s:Surface)->@location(0) vec4f{
 let v=normalize(g.eye.xyz-s.p);
 let n=normalize(s.n);
 let nv=dot(n,v);
 if nv<=0. {discard;}
 let grazing=pow(1.-nv,3.);
 let r=reflect(-v,n);
 let land=vec3f(.042,.086,.101);
 let sky=mix(land,skyBase(r),smoothstep(-.12,.09,r.y));
 let light=sat(dot(r,g.sun.xyz));
 let haze=pow(light,37.)*.076+pow(light,470.)*1.83;
 let coat=mix(vec3f(.011,.041,.065),vec3f(.21,.108,.045),grazing);
 let cloud=fbm(r.xz*2.8+r.y*4.+g.eye.w*.003);
 let polish=sky*(.14+.43*grazing)+sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r.y*4.));
 let sheen=.265+.57*grazing+.212*smoothstep(.82,.999,light);
 return vec4f(tonemap(coat+polish).rgb,sat(sheen));
}
