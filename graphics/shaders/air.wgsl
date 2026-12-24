// Shared by the animated folds and the plume volume.
fn arcSocket(side:f32)->vec3f{return vec3f(side*.925,0.,6.32);}
fn arcJetTurn(q:vec3f,side:f32,bend:f32)->vec3f{
 let tilt=(.267*g.controls.x+.077*g.controls.y*side)*bend;
 let steer=.032*g.controls.z*bend;
 let yz=rotate(q.yz,tilt);
 let xz=rotate(vec2f(q.x,yz.y),steer);
 return vec3f(xz.x,yz.x,xz.y);
}
fn articulate(v:MeshIn)->Surface{
 var p=v.p;var n=v.n;
 let w=abs(p.x);let sign_x=sign(p.x);
 if v.part>=20. {
   let pos=(g.body*vec4f(p,1.)).xyz;
   return Surface(g.vp*vec4f(pos,1.),pos,(g.body*vec4f(n,0.)).xyz,v.c,p,v.part,vec2f(0.));
 }else if v.part==15.{
   // Each shell is rigid. All passes use the same body-space pivot.
   let hinge=g.tail.zw;
   let angle=select(g.tail.x,g.tail.y,p.x>0.);
   p=vec3f(p.x,rotate(p.yz-hinge,angle)+hinge);
   n=vec3f(n.x,rotate(n.yz,angle));
 }else if v.part>=3.&&v.part<9.{
   let i=u32((v.part-3.)/2.);
   let side=select(select(1.,-1.,i==1u),0.,i==0u);
   let hub=wheel_hub(i);
       let pivot=vec3f(side*1.7,-.27,hub.z);
   let fold=1.-smoothstep(.015,.985,g.controls.w);
   let stroke=g.gear[i]+.213*fold*fold-select(.0,.10,i==0u);
   let len=select(1.33,1.43,i==0u);
   p-=pivot;
   if (u32(v.part)-3u)%2u==1u{
     let a=-g.gear.w/hub.w;
     let v2=rotate(p.yz+vec2f(len,0.),a);
     p=vec3f(p.x,v2.x-len+stroke,v2.y);n=vec3f(n.x,rotate(n.yz,a));
   }else{p.y*=1.-stroke/len;}
   if i==0u{
      p=vec3f(p.x,rotate(p.yz,1.74*fold));n=vec3f(n.x,rotate(n.yz,1.74*fold));
   }else{
      p=vec3f(rotate(p.xy,-side*1.89*fold),p.z);n=vec3f(rotate(n.xy,-side*1.89*fold),n.z);
   }
   p+=pivot;p.y+=select(.087,.204,i==0u)*fold;
 }else if v.part==9.{
   // Lock the entire zigzag joint. Rotate only the folded ends.
   let pin=arcSocket(sign_x);
   let bend=smoothstep(6.32,6.71,p.z);
   let flex=(.13*g.power.z-.031*g.power.y)*bend;
   p-=pin;
   p=arcJetTurn(vec3f(p.xy*vec2f(1.,1.+flex),p.z),sign_x,bend)+pin;
   n=arcJetTurn(n,sign_x,bend);
 }else if v.part==10.||v.part==13.{
   let pin=vec2f(1.01,.531);
   let a=-1.013*smoothstep(.02,.99,g.climate.w);
   if v.part==10.{
     p=vec3f(p.x,rotate(p.yz-pin,a)+pin);
     n=vec3f(n.x,rotate(n.yz,a));
   }else{
     // A rod follows the actual lid point, with the bottom socket fixed.
     let upper=vec2f(.91,1.727);
     let lower=vec2f(.961,.908);
     let top=rotate(upper-pin,a)+pin;
     let axis=upper-lower;
     let weight=sat(dot(p.yz-lower,axis)/dot(axis,axis));
     let twist=atan2(top.y-lower.y,top.x-lower.x)-atan2(axis.y,axis.x);
     let r=rotate(p.yz-mix(lower,upper,weight),twist);
     p=vec3f(p.x,mix(lower,top,weight)+r);
     n=vec3f(n.x,rotate(n.yz,twist));
   }
 }else if v.part==11.||v.part==12.{
   let nose=v.part==12.;
   let pin=vec2f(sign_x*select(.655,.399,nose),select(-.675,-.59,nose));
   let a=sign_x*select(-.834,1.24,nose)*smoothstep(.002,.32,g.controls.w);
   p=vec3f(rotate(p.xy-pin,a)+pin,p.z);
   n=vec3f(rotate(n.xy,a),n.z);
 }else if p.y>.8&&w>1.68&&p.z>4.58{
   // Keep the tips of the swept vertical tails rigid while the moving
   // portion follows its swept hinge. Transform both skin and trim.
   let hinge=4.59+.317*p.y;
   let a=.283*g.controls.z*smoothstep(.8,1.14,p.y);
   if p.z>hinge{
     let hinge_x=sign_x*(1.415+.521*p.y);
     let xz=rotate(vec2f(p.x-hinge_x,p.z-hinge),a);
     p=vec3f(xz.x+hinge_x,p.y,xz.y+hinge);
     let rn=rotate(n.xz,a);
     n=vec3f(rn.x,n.y,rn.y);
   }
 }else if w>2.23&&abs(p.y)<.4 {
   let edge=4.52-(w-1.33)*.17;
   let hinge=edge-(1.-.112*(w-1.3))*1.97;
   if p.z>hinge && p.z<=edge+.15{
     let droop=smoothstep(.25,1.,g.controls.w)*(1.-smoothstep(4.8,6.6,w));
     let command=select(g.flap.x,g.flap.y,p.x>0.);
     let a=smoothstep(2.23,2.86,w)*clamp(command+.113*droop*(1.-sat(abs(command)/.4363323)),-.4363323,.4363323);
     let pivot=vec2f(-.051*(w-4.5),hinge);
     p=vec3f(p.x,rotate(p.yz-pivot,a)+pivot);
     n=vec3f(n.x,rotate(n.yz,a));
   }
 }
 let l=(g.body*vec4f(p,1.)).xyz;
 return Surface(g.vp*vec4f(l,1.),l,(g.body*vec4f(n,0.)).xyz,v.c,select(p,v.p,v.part==15.||v.part==9.),select(v.part,0.,v.part==15.),vec2f(0.));
}
@vertex fn air_vs(v:MeshIn)->Surface{return articulate(v);}
@vertex fn shadow_vs(v:MeshIn)->@builtin(position) vec4f{return g.light*vec4f(articulate(v).p,1.);}
// The player's skin is seen from close up. Everyone else needs the air between.
fn craft_air(c:vec3f,p:vec3f)->vec3f{
 if g.craft.x<.5 {return c+flame_add;}
 return fog(c,p);
}
// Airliner airframe and radar dome (part 40). Paint is linear here.
fn airliner(s:Surface,n:vec3f,r:vec3f,nv:f32,nl:f32,vis:f32)->vec4f{
 var base=s.paint.rgb;
 if g.craft.y>.5 && base.b>base.r*1.4 {base=vec3f(base.b*1.25,base.g*.20,base.r);}
 if abs(s.paint.w-4.)<.35 {return tonemap(fog(base*2.5,s.p));}
 flame_add=base*flame_lighting(g.origin.xyz+s.p,n,normalize(g.eye.xyz-s.p),1.).diffuse;
 let pane=abs(s.paint.w-3.)<.35;
 let edge=pow(1.-nv,4.);
 let up=sat(.5+.5*n.y);
 let sky=mix(vec3f(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r.y));
 var c=base*(late_fill()*vec3f(.80,.90,1.)*(.15+.33*up)+sunColor()*nl*vis*1.15);
 c+=sky*select(.035+.22*edge,.43,pane)+sunColor()*vis*.6*pow(sat(dot(r,g.sun.xyz)),90.);
 if at_night() {c=base*vec3f(.022,.030,.050)*(.4+.6*up)+skyBase(r)*(.03+.15*edge);}
 return tonemap(fog(c,s.p));
}
fn band(x:f32,w:f32,aa:f32)->f32{return 1.-smoothstep(w,w+aa,abs(fract(x+.5)-.5));}
fn brdf(n:vec3f,v:vec3f,l:vec3f,rough:f32,f0:vec3f)->vec3f{
 let h=normalize(v+l);let nh=sat(dot(n,h));let nv=max(.001,dot(n,v));let nl=max(.001,dot(n,l));
 let a2=sq(rough*rough);let k=sq(rough+1.)*.125;
 let d=a2/(PI*sq(nh*nh*(a2-1.)+1.));
 let f=f0+(1.-f0)*pow(1.-sat(dot(v,h)),5.);
 return f*d/(4.*mix(nv,1.,k)*mix(nl,1.,k));
}
// Night clearcoat reflects the local scene rather than a city-wide wash.
// Use the same signed material tags and stable window cells as the facades.
fn night_air_reflection(p:vec3f,n:vec3f,r:vec3f,rough:f32)->vec3f {
 let sky=skyBase(r)*.036*smoothstep(-.15,.18,r.y);
 if g.optics.x<.5 || g.origin.w>.5 || p.y>1350. || (p.y>420. && r.y>=0.) {return sky;}
 let o=p+.08*n;
 let hit=city_ray(o,r,1100.);
 var light=vec3f(0.);
 if hit.d<1100. {
    let q=o+r*hit.d;
    light=(street_lux(q,hit.face)+flame_spread(q,hit.face))*hit.color.rgb;
    if abs(hit.face.y)<.5 && hit.color.w>=0. {
       let ordinary=hit.color.w==49. || fract(hit.color.w)>.125;
       let fp=clamp(hit.d*(.002+.009*rough),.15,4.);
       light+=room_light(q,hit.face,fp,hit.color.w>=32.,false,ordinary);
    }
 }else if r.y<-.02 {
    var t=-o.y/r.y;
    if t>1450. {return sky;}
    t=(bed(o.xz+t*r.xz)-o.y)/r.y;
    if t<0. || t>1100. {return sky;}
    let ground=o+t*r;
    light=.49*street_lux(ground,vec3f(0.,1.,0.));
    if ground.y>.2 {light+=battle_scorch(ground,vec3f(.15))*flame_spread(ground,vec3f(0.,1.,0.));}
 }else {return sky;}
 return min(light,vec3f(1.8))*(1.-.85*rough);
}
@fragment fn air_fs(s:Surface)->@location(0) vec4f{
 let p=s.local;let x=abs(p.x);let z=p.z;
 let v=normalize(g.eye.xyz-s.p);
 let normal=select(normalize(cross(dpdx(s.p),dpdy(s.p))),normalize(s.n),length(s.n)>.1);
 let n=select(-normal,normal,dot(normal,v)>0.);
 // Twilight: no shadow-map sample, shadow ray or solar key, lobe or
 // highlight. Sky fill, reflections and lamps stay. Night is unchanged.
 let nosun=no_direct_sun();
 let l=g.sun.xyz;let nl=select(sat(dot(n,l)),0.,nosun && !at_night());
 var sunMask=1.;
 var vis=0.;
 if !nosun {
    sunMask=fuselage_sun(s.p,n,nl);
    vis=sunMask*(1.-.96*max(g.atmosphere.z,horizon_shadow(g.origin.xyz+s.p)))*sun_visibility(g.origin.xyz+s.p);
    if g.optics.x>.5 {vis*=town_sun(s.p+g.origin.xyz,0.);}
    else {vis*=district_shadow(s.p);}
 }
 let evening=(1.-smoothstep(.16,.58,l.y))*(1.-.74*sat(g.climate.x));
 let r=reflect(-v,n);let nv=sat(dot(n,v));
 if s.part>=40. {return airliner(s,n,r,nv,nl,vis);}
 if s.part>=20. {
    let base=s.paint.rgb*s.paint.rgb;
    if s.paint.w>2.5 {return tonemap(s.paint.rgb*1.6);}
    let metal=s.paint.w>.5;
    let lens=s.paint.w>1.5;
    let hemi=.32+.20*n.y;
    let key=mix(vec3f(1.1,.61,.32),vec3f(1.19,1.11,1.),g.sun.w);
    let fresnel=pow(1.-nv,4.);
    let spec=pow(sat(dot(r,l)),select(28.,95.,metal))*vis;
    var c=base*(late_fill()*vec3f(.76,.88,1.)*hemi+key*nl*vis)+key*spec*select(.11,.5,metal);
    c+=vec3f(.53,.72,.94)*sat(r.y+.2)*(fresnel*.14+select(.008,.071,lens));
    if at_night(){c=base*vec3f(.022,.034,.065)*hemi+vec3f(.01,.019,.032)*fresnel;}
    return tonemap(c);
 }
 let alloy=abs(s.paint.w-2.)<.35;
 let glass=s.part==2.;
 let panel=s.part==0.&&s.paint.w<2.5;
 let enamel=s.paint.w<1.5;
 let rubber=abs(s.paint.w-7.)<.35;
 let aft=s.part==9.||s.part==14.;
 let metal=select(select(.0,.33,enamel),.865,alloy);
 var c=pow(max(s.paint.rgb,vec3f(.001)),vec3f(1.78));
 let fin=p.y>.84&&x>1.6;
 let wing=p.y<.44&&x>2.15;
 let u=x-1.33;
 let chord=4.52-u*.17-z;
 let port=select(x+p.y*.36,p.y,fin);
 let uv=select(vec2f(port*1.56,z*.761-.17*port),vec2f((u+.17*z)*1.046,chord*1.03),wing);
 let aa=max(vec2f(.001),fwidth(uv));
 let detail=1.-smoothstep(.042,.178,max(aa.x,aa.y));
 let seam=max(band(uv.x,.0027,aa.x),band(uv.y,.0033,aa.y));
 let bevel=max(band(uv.x-.005,.0025,aa.x),band(uv.y-.006,.0035,aa.y));
 let pitch=uv.y*10.;
 let rivets=band(uv.x-.024,.007,aa.x)*band(pitch,.064,aa.y*10.);
 let grain=noise(floor(uv)*.41);
 let variation=noise(vec2f(uv.x*96.,uv.y*13.));
 var chrome=0.;
 if panel {
   let bright=c.r>.25&&c.b>.2;
   if bright&&wing{
      let stripe=z-1.62-(x-4.)*.635;
      if abs(stripe)<.47{c=vec3f(.012,.041,.085);}
      if abs(stripe-.065)<.085||abs(stripe-.68)<.048||x>7.63{c=vec3f(.973,.236,.015);}
      if abs(stripe+.527)<.016||abs(x-7.449)<.027{chrome=.72;}
   }
   if fin{
      let stripe=p.y+.206*z;
      if stripe>2.48{c=vec3f(.012,.032,.069);}
      if abs(stripe-3.74)<.163||p.y>3.13{c=vec3f(1.,.28,.018);}
      if abs(stripe-3.48)<.044{c=vec3f(.92,.89,.84);}
      let hinge=abs(z-4.59-.317*p.y);
      c*=1.-.68*(1.-smoothstep(.006,.012+aa.y,hinge))*detail;
   }
   if bright&&!wing&&!fin{
      c*=vec3f(.845,.923,.972);
      let copper=1.-smoothstep(.026,.032+aa.y,abs(x-.812+.073*z));
      let enamel_arc=smoothstep(2.32,3.25,z)*(1.-smoothstep(5.3,6.09,z));
      c=mix(c,vec3f(.836,.231,.055),copper*enamel_arc);
   }
   c=mix(c,vec3f(.31,.36,.408),chrome);
   c*=1.+.105*(grain-.5)+(.156*bevel-.474*seam-.504*rivets)*detail;
 }
 // Red team: gunmetal skin with crimson in place of the orange markings.
 if g.craft.y>.5 && enamel && !glass {
   let accent=step(.45,c.r)*step(c.b*2.2,c.r);
   c=mix(dot(c,vec3f(.3,.5,.2))*vec3f(.47,.45,.42)+.010,vec3f(.62,.018,.014),accent);
 }
 if g.craft.z>.01 {
   let burnt=smoothstep(.62-.45*g.craft.z,.80-.30*g.craft.z,.65*noise3(p*1.1)+.35*noise3(p*4.3));
   c*=1.-.86*burnt;
 }
 // Vary satin vs polished trim with the actual plate finish. The subtle
 // cool/warm change across adjacent metal panels avoids uniform grey chrome.
 let silver=alloy&&s.part==1.&&z<6.51;
 if silver{
   c*=mix(vec3f(.893,.957,1.08),vec3f(1.047,.98,.919),grain);
 }
 let polish=sat(metal+chrome);
 let satin=select(.362,.309-.081*sat(c.g),silver);
 let rough=select(select(select(.31,satin,alloy)+.094*(grain-.5)+.092*(variation-.5)*detail,.812,rubber),.143,glass);
 var env=mix(vec3f(.032,.081,.103),skyBase(r),smoothstep(-.22,.103,r.y));
 let drift=marine_drift()*.00038;
 let distant=.39*noise(r.xz*4.12-drift)+.14*noise(r.xz*11.4-drift*2.76);
 env+=smoothstep(.21,.464,distant)*sat(r.y*12.)*.39;
 // Broad horizon reflection plus a narrow clearcoat highlight. The grain
 // fades as soon as a screen pixel can no longer resolve the brushing.
 env+=vec3f(.43,.482,.53)*exp(-abs(r.y-.044)*18.);
 let f0=mix(vec3f(.044),c,polish);
 let fs=f0+(1.-f0)*pow(1.-nv,5.);
 // Keep broad skylight in shade but remove the solar lobe from
 // reflections behind an occluder. Low sun casts a crisp warm key.
 let skyReach=sat(n.y*.57+.5);
 let occluded=(1.-sunMask)*smoothstep(.018,.161,nl);
 let fill=late_fill()*(.087+.246*skyReach)*vec3f(.76,.88,1.)*(1.-.31*evening)*(1.-.29*occluded);
 let key=sunColor()*nl*vis*(1.04+1.12*evening);
 let sunLobe=sat(dot(r,l));
 let blocked=1.-vis;
 env=max(vec3f(.0),env-sunColor()*blocked*(.454*pow(sunLobe,23.)+.81*pow(sunLobe,162.)+1.02*pow(sunLobe,920.)));
 env*=(1.-.38*occluded)*(1.-.27*evening);
 var color=c*(fill+key)*(1.-polish*.69);
 color+=env*fs*(.94-.36*rough);
 color+=min(brdf(n,v,l,rough,f0),vec3f(3.8))*sunColor()*nl*vis*1.71;
 if enamel||alloy{
   let coat=.048+.332*pow(1.-nv,3.);
   let clear=pow(sat(dot(r,l)),249.);
   color+=coat*(env*.78+sunColor()*vis*clear*4.1);
 }
 if aft && enamel {
   let fold=abs(x-arcSocket(1.).x);
   let joint=z+.722*fold-.278*smoothstep(.398,.493,fold);
   let contact=smoothstep(5.85,6.34,joint);
   color*=1.-.42*contact;
   let jointMark=1.-smoothstep(.001,.008+aa.x,abs(joint-6.177));
   let hardware=1.-smoothstep(.005,.015+aa.x,length(vec2f(joint-6.137,fract(fold*8.45+.28)*.119-.06)));
   color*=1.-(.24*jointMark+.32*hardware)*detail*smoothstep(.17,.28,x);
   color*=1.-.27*max(band(z*.938,.0038,aa.y),band((x-.16*z)*1.13,.003,aa.x))*detail;
 }
 if aft && alloy {
   // Brushed, neutral metal. Dark expansion joints stay dark even at
   // grazing incidence. Brush coordinates are fixed to the rest pose.
   let grainMask=1.-smoothstep(.006,.037,aa.x+aa.y);
   let brush=1.+grainMask*(.37*(noise(vec2f(x*81.,z*8.))-.5)+.134*(noise(vec2f(x*33.,z*19.))-.5));
   let broad=.16+.37*skyReach+.23*sat(r.y)+.11*pow(1.-nv,2.);
   let bandSky=pow(sat(1.-abs(r.y-.15)),8.);
   let brushedLight=(.027+.21*bandSky)*(.18+.82*skyReach);
   let seamShade=1.-.24*(1.-smoothstep(.017,.093,abs(x-arcSocket(1.).x)));
   let brushedWear=.83+.17*noise(vec2f(x*5.,z*11.));
   let soot=1.-.31*smoothstep(6.21,7.09,z);
   let skyLight=mix(vec3f(.79,.84,.94),vec3f(1.,.97,.89),skyReach);
   let satinMetal=c*brush*soot*brushedWear*(broad*skyLight+key*.38);
   color=satinMetal+(brushedLight*skyLight+min(vec3f(.42),color)*.16)*smoothstep(.03,.19,c.g);
   color*=seamShade;
   if s.part==9. {
      let folded=abs(x-arcSocket(1.).x);
      let border=abs(z+.46*folded-7.161);
      let wear=1.-smoothstep(.01,.13,border);
      let darken=mix(vec3f(.75,.69,.63),vec3f(1.),smoothstep(.08,.28,border));
      color=color*darken+.105*wear*sat(nl+.18)*smoothstep(.052,.14,c.g);
   }
   if p.y<0. {color*=.49;}
   if s.part==14. && x<.23 {
      let groove=1.-smoothstep(.004,.016+aa.x,abs(x-.059));
      color*=1.-.49*groove*detail;
   }
 }
 if glass{
   let tint=mix(vec3f(.009,.026,.045),vec3f(.126,.086,.044),pow(1.-nv,1.6));
   color=tint+env*(.13+.26*pow(1.-nv,2.))+vec3f(.95,.56,.22)*vis*pow(sat(dot(r,l)),356.);
 }
 if at_night(){
    // Cool diffuse skylight on upward faces, narrow highlights on curved
    // metal. Compress bright reflected windows without lifting black paint.
    let coat=.024+.033*polish+.084*pow(1.-nv,3.);
    let reflected=night_air_reflection(s.p+g.origin.xyz,n,r,min(.94,rough+.27));
    // A narrow cool bank of skylight picks out the shoulder of the
    // fuselage. Use world normals so roll moves the highlights across it.
    let horizonBand=exp(-abs(r.y-.14)*22.)*polish*skyReach;
    let skyKey=sat(dot(n,normalize(vec3f(-.68,.76,.14))));
    let diffuse=.042+.33*pow(skyReach,4.)+.67*pow(skyKey,3.);
    let finish=mix(c,vec3f(dot(c,vec3f(.21,.72,.07))),.38);
    color=finish*vec3f(.021,.026,.034)*diffuse
        +coat*reflected/(1.+5.*reflected)+vec3f(.025,.028,.034)*horizonBand;
    // Glow of the Arc07 tip lenses and strips.
    if x>3.8 && s.occlusion.x<.5 {
       let tip=vec3f(x-7.956,p.y+.105,z-1.94);
       let nav=select(vec3f(1.,.007,.002),vec3f(.002,1.,.19),p.x>0.);
       let strip=vec3f(max(0.,abs(x-5.805)-1.355),p.y-.08+.051*(x-4.5),z-1.70);
       color+=nav*.115*exp(-dot(tip,tip)*5.)+vec3f(.001,.012,.014)*exp(-dot(strip,strip)*12.);
    }
    if z>5.8 && x<2.4 {
       let hot=vec3f(x,p.y,z)-vec3f(.925,0.,7.09);
       color+=vec3f(.055,.012,.002)*exp(-dot(hot,hot)*1.63)*g.power.z;
    }
    if abs(s.paint.w-10.)<.2 {color=s.paint.rgb*.21;}
    if abs(s.paint.w-11.)<.2 {color=s.paint.rgb*2.3;}
    if abs(s.paint.w-4.)<.2 {color=3.7*c;}
 }
 if (!at_night() && abs(s.paint.w-4.)<.2)||abs(s.paint.w-6.)<.2{color+=c*(2.+3.*pow(max(0.,sin(g.eye.w*6.28)),20.));}
 // The dark backplate and inset tiles receive no emission in dry flight.
 if s.part==9. && (s.paint.w==9. || s.paint.w==12.) {
    let heat=g.power.z;
    let local=vec2f(x,p.y)-arcSocket(1.).xy;
    let bar=abs(local.y+.019*sin(local.x*6.+g.eye.w*4.));
    let hot=(1.-smoothstep(.02,.26,bar))*(1.-.56*smoothstep(.32,.65,abs(local.x)));
    let noiseShimmer=noise(local*vec2f(17.,4.)+g.eye.w*vec2f(.7,8.));
    let inner=s.paint.w==9.;
    let ramp=mix(vec3f(1.,.05,.008),vec3f(1.,.42,.081),hot);
    let sideFade=1.-.9*smoothstep(.49,.706,abs(local.x));
    let gain=select(.01+.058*hot,.036+2.16*hot*hot,inner)*(.56+.65*noiseShimmer);
    let glint=1.-smoothstep(.13,.225,bar);
    let reflected=c*(fill+key*.07+.09)*select(.47+glint*.85,.28,inner);
    let ember=smoothstep(.10,.32,bar)*(.69+.31*noiseShimmer);
    let line=1.-smoothstep(.19,.46,abs(local.x));
    color=select(reflected,color*.14,at_night())+ramp*heat*gain*sideFade;
    if !inner {
       let depth=z+.17*abs(local.x)+.032*(noiseShimmer-.5);
       let recess=1.-smoothstep(.49,.73,abs(local.x));
       let rail=1.-smoothstep(.18,.23,bar);
       let hotEdge=1.-smoothstep(6.51,6.96,depth);
       let thinCore=exp(-sq((depth-6.65)*10.1))*recess;
       let coreColor=mix(vec3f(.74,.026,.005),vec3f(1.,.243,.014),thinCore);
       color+=heat*coreColor*ember*(hotEdge*.33+thinCore*select(1.63,.62,at_night()))*(.76+line*.5);
       color+=heat*rail*hotEdge*vec3f(.51,.097,.008)*(.54+noiseShimmer)*sideFade;
    }
 }
 if max(g.aero.x,max(g.pulse.x,g.pulse.y))>.007 {
   let mist=mist_volume(-v,length(g.eye.xyz-s.p),s.clip.xy);
   color=mix(color,mist.color.rgb,mist.color.a);
 }
 if !at_night() && (abs(s.paint.w-10.)<.2 || abs(s.paint.w-11.)<.2) {discard;}
 // Do not let the exterior opaque hood/seat intersect the pilot's eyes.
 // Reflections still use the complete aircraft.
 if g.seat.w>.5 && g.origin.w<.5 && (glass || (x<1.12 && z> -5.73 && z< -1.43)) {discard;}
 let blaze=flame_lighting(g.origin.xyz+s.p,n,v,.16);
 flame_add=c*blaze.diffuse+blaze.gloss*(.35+.65*polish);
 return tonemap(craft_air(color,s.p));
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
 if at_night(){
    // Full-strength scene reflection, independent of glass transmission.
    let reflected=night_air_reflection(s.p+g.origin.xyz,n,r,0.);
    let sky=skyBase(r)*smoothstep(-.09,.20,r.y);
    let moon=pow(sat(dot(r,MOON)),510.)*moon_strength();
    let sheen=vec3f(.042,.052,.069)*exp(-abs(r.y-.18)*32.)*sat(n.y);
    let coat=reflected+sky+sheen+vec3f(.54,.74,1.)*moon;
    let highlight=smoothstep(.027,.41,max(coat.r,max(coat.g,coat.b)));
    return vec4f(tonemap(craft_air(coat,s.p)).rgb,.37+.42*grazing+.18*highlight);
 }
 let land=vec3f(.042,.086,.101);
 let sky=mix(land,skyBase(r),smoothstep(-.12,.09,r.y));
 let light=select(sat(dot(r,g.sun.xyz)),0.,at_night()||no_direct_sun());
 let haze=pow(light,37.)*.076+pow(light,470.)*1.83;
 let coat=mix(vec3f(.011,.041,.065),vec3f(.21,.108,.045),grazing)*select(1.,.076,at_night());
 // Keep the pilot visible at normal incidence. Approximate the second
 // interface by sampling the environment along the transmitted direction;
 // the actual interior still comes through via the existing alpha pass.
 let through=refract(-v,n,.667);
 let tint=vec3f(.49,.81,.913)*mix(horizon(),skyBase(through),smoothstep(.02,.6,through.y));
 let edge=pow(1.-nv,5.);
 let film=mix(vec3f(.79,.963,1.08),vec3f(1.09,.886,.715),smoothstep(.24,.86,1.-nv));
 let cloud=fbm(r.xz*2.8+r.y*4.-marine_drift()*.00038);
 let polish=sky*(.14+.31*grazing+.24*edge)+sunColor()*(haze+.089*smoothstep(.42,.78,cloud)*sat(r.y*4.));
 let sheen=.212+.426*grazing+.284*edge+.293*smoothstep(.82,.999,light);
 return vec4f(tonemap(craft_air(coat+polish*film+tint*.052*(1.-edge),s.p)).rgb,sat(sheen));
}

// Integrate a short angular exposure analytically instead of strobing
// opaque blades on a 30 Hz display. Each opposite pair shares a direction.
@fragment fn rotor_fs(s:Surface)->@location(0) vec4f {
 let corner=sign(s.local.xz);
 let q=s.local.xz-corner*vec2f(1.88,1.52);
 let r=length(q);
 let edge=max(.006,fwidth(r));
 let disk=smoothstep(.08,.12,r)*(1.-smoothstep(1.21-edge,1.21+edge,r));
 let phase=corner.x*corner.y*(g.eye.w*28.+.48)+corner.x*.71+corner.y*.32;
 let blade=abs(rotate(q,-phase-.12*r*r).y);
 let width=.078+.32*r;
 let sweep=1.-smoothstep(.06,width,blade);
 let paint=smoothstep(1.09,1.115,r)*(1.-smoothstep(1.15,1.18,r));
 let col=mix(vec3f(.018,.024,.031),vec3f(.87,.34,.027),paint);
 let alpha=disk*(.058+.34*sweep+.11*(1.-smoothstep(.12,.38,r)));
 return vec4f(tonemap(col*select(.04,.52+.45*g.sun.w,!at_night())).rgb,alpha);
}
