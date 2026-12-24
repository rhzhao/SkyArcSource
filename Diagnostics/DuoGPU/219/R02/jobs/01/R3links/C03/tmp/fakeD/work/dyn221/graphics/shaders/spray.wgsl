struct TrailIn{
 @location(0) anchor:vec4f, @location(1) track:vec4f, @location(2) flow:vec4f,
}
struct Particle{
 @builtin(position) pos:vec4f,@location(0) uv:vec2f,@location(1) tint:vec4f,@location(2) brush:vec2f
}
fn corner(i:u32)->vec2f{
 let x=select(-1.,1.,i==1u||i==4u||i==5u);
 let y=select(-1.,1.,i==2u||i==3u||i==5u);
 return vec2f(x,y);
}
fn billboard(center:vec3f,uv:vec2f,sz:vec2f,angle:f32,tint:vec4f,brush:vec2f)->Particle{
 let a=g.vp*vec4f(center,1.);
 let k=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 let off=rotate(uv*sz,angle)*vec2f(g.size.y/g.size.x,1.)*k;
 return Particle(a+vec4f(off,0.,0.),uv,tint,brush);
}
// Short, staggered fans along the shoreline. Use the same depth phase as
// the advancing lip, then let each droplet follow a ballistic arc.
fn shore_spray(v:TrailIn,vid:u32)->Particle{
 let id=f32(vid/6u);
 let lake=v.flow.x;
 let axis=v.track.xy;
 let along=vec2f(-axis.y,axis.x);
 let seed=dot(v.track.zw,vec2f(.41,.37))+id*.91;
 let a=hash(seed);let b=hash(seed+4.2);let c=hash(seed+7.4);
 let k=mix(1.,.60,lake);
 let lateral=along*((a-.5)*15.);
 let pos=v.track.zw+lateral;
 let phase=wash_phase(pos,g.eye.w,lake);
 let t=fract(phase-.45-.08*b)/mix(.294,.412,lake);
 let speed=(2.8+3.2*b)*k*(.69+.31*v.flow.y);
 let foglet=id<17.;
 let y=.06+t*(speed-4.905*t)*select(1.,.55,foglet);
 let offset=lateral+axis*((t*(1.9+2.8*c)-2.8)*k)+along*((a-.5)*1.6*t);
 let p=v.anchor.xyz+vec3f(offset.x,y,offset.y);
 let range=length(p-g.eye.xyz);
 let fade=smoothstep(.0,.095,t)*(1.-smoothstep(.54,1.,t*5.2/speed))*(1.-smoothstep(44.,128.,range));
 let size=select(vec2f(.027,.056)*(.5+c),vec2f(1.53,.48)*(.86+c+t),foglet)*k;
 let alpha=fade*select(.89,.27,foglet);
 // Twilight: the baked solar exposure becomes the uniform umbra.
 let tint=mix(vec3f(.48,.39,.59),vec3f(.98,.74,.70),sat(y*.54+.21*b))*sqrt(water_light(select(v.flow.z,0.,no_direct_sun() && !at_night())));
 return billboard(p,corner(vid%6u),select(vec2f(0.),size,alpha>.001),(a-.5)*.5,vec4f(tint,alpha),vec2f(select(0.,1.,foglet),seed));
}
@vertex fn spray_vs(v:TrailIn,@builtin(vertex_index) vid:u32)->Particle{
 if v.anchor.w<0.{return shore_spray(v,vid);}
 let id=vid/6u;
 let sign_x=select(-1.,1.,id%2u==1u);
 let k=select(v.flow.x,v.flow.y,sign_x>0.);
 let j=id/2u;
 let seed=f32((u32(v.anchor.w)*73u+id*179u)%1021u);
 let a=hash(seed);let b=hash(seed+1.3);let c=hash(seed+3.7);let d=hash(seed+7.);
 let time=max(.0,g.eye.w-v.track.w);
 let u=vec2f(-v.track.y,v.track.x);
 let power=sqrt(sat(k*1.38));
 let fade=smoothstep(.0,.026,time);
 let speed=clamp(v.track.z/250.,.55,1.47);
 let age=time*(.91+.21*a);
 let phase=v.anchor.w;
 let burst=.84+.32*sin(phase*.373+sign_x*2.4)+.22*cos(phase*.807-sign_x*.5);
 let radius=1.46+2.6*burst+.89*sin(phase*2.81)+(4.+39.*power)*speed*age/(1.+age*1.56);
 let peak=pow(age,.78)*exp(-age*3.94)*power*burst;
 var height=peak*(16.+13.*a)*v.flow.w;
 var side=radius*(.67+.56*c)+.9*b+sin(11.*age+2.7*c)*peak*10.;
 var alpha=fade*k*1.26;
 var dim=vec2f(1.+age*2.5);
 var spin=a*3.;
 var detail=1.;
 if j<8u{
   // Rolling sheet, anchored to the world where the aircraft passed.
   let curve=.12+1.72*c+age*2.64;
   side=radius+.85*b+peak*16.*sin(curve);
   height=peak*24.*(1.-cos(curve))*v.flow.w+.15;
   dim=vec2f(.97+age*2.75,.67+age*3.72);
   alpha*=.58*(1.-smoothstep(.08,.46,age));
   spin=sign_x*(.8-curve);
 }else if j<29u{
   // Ballistic spray, then drag. The direction belongs to the historical tick.
   let t=age*(.8+.42*c);
   side=1.6+burst*2.28+c*2.11+t*(12.+53.*b)*power/(1.+t*1.04);
   height=(t*(6.+a*42.)*power*v.flow.w-8.5*t*t)/(1.+t*2.2);
   dim=vec2f(.017+.067*d,.031+.22*d*(1.-sat(t)));
   spin=-sign_x*(.42+1.31*b);
   alpha*=1.91*(1.-smoothstep(.22,.95,age));detail=0.;
 }else{
   // A soft, widening fine-mist volume. Do not leave a persistent centre streak.
   height=(.31+height*.83+4.41*b*age+pow(age,1.32)*(.44+.55*g.climate.x));
   side+=age*(4.*d-2.);
   dim=vec2f(1.23+age*4.85,1.2+age*3.);
   alpha*=.21*(1.-smoothstep(.065,2.35,age))*exp(-age*1.74);
 }
 let drift=v.track.xy*(c*5.6-2.8+age*(7.+5.*d))+u*(side*sign_x+v.flow.z*age*8.);
 // Wind displaces the slow mist more than the ballistic droplets.
 let sail=select(.14,.88,j>=29u);
 let breeze=vec2f(1.,-.47)*age*age*(.84+2.4*g.climate.x)*sail;
 let local=drift+breeze;
 let p=v.anchor.xyz+vec3f(local.x,height+(a-.5)*.63,local.y);
 if alpha<.001||height< -.3||age>2.44{alpha=0.;dim=vec2f(0.);}
 return billboard(p,corner(vid%6u),dim,spin,vec4f(mix(vec3f(.633,.77,.89),vec3f(.99,.933,.806),sat(height*.15))*select(1.,.073,at_night()),alpha),vec2f(detail,c*27.));
}
// Draw the front faces of two local volumes. The ray integral preserves
// the flattened silhouette at every camera angle, including directly aft.
struct Flame {
 @builtin(position) clip:vec4f,
 @location(0) q:vec3f,
 @location(1) eye:vec3f,
 @location(2) side:f32,
}
fn flame_extent()->vec3f {return vec3f(1.14,.85,.68+3.55*g.power.z);}
@vertex fn plume_vs(@builtin(vertex_index) vid:u32)->Flame{
 let side=select(-1.,1.,vid>=36u);
 let face=(vid/6u)%6u;
 let axis=face/2u;
 let sign_dir=select(-1.,1.,face%2u==1u);
 let size=flame_extent();
 let center=vec3f(0.,0.,size.z);
 let basis=mat3x3f(arcJetTurn(vec3f(1.,0.,0.),side,1.),
                   arcJetTurn(vec3f(0.,1.,0.),side,1.),
                   arcJetTurn(vec3f(0.,0.,1.),side,1.));
 let pin=arcSocket(side)+basis*vec3f(0.,0.,.60);
 let eye=transpose(basis)*((transpose(g.body)*vec4f(g.eye.xyz,0.)).xyz-pin);
 let uv=corner(vid%6u);
 var q=center;
 q[axis]+=sign_dir*size[axis];
 q[(axis+1u)%3u]+=uv.x*size[(axis+1u)%3u];
 q[(axis+2u)%3u]+=uv.y*size[(axis+2u)%3u];
 let world=g.body*vec4f(pin+basis*q,1.);
 var clip=g.vp*vec4f(world.xyz,1.);
 if (eye[axis]-center[axis])*sign_dir<=size[axis] {clip=vec4f(0.,0.,-1.,1.);}
 return Flame(clip,q,eye,side);
}
@fragment fn plume_fs(f:Flame)->@location(0) vec4f{
 let v=normalize(f.q-f.eye);
 let sz=flame_extent();
 let end=sz*sign(v)+vec3f(0.,0.,sz.z);
 let far=select(vec3f(1e4),(end-f.q)/select(vec3f(1.),v,abs(v)>vec3f(.00001)),abs(v)>vec3f(.00001));
 let segment=max(0.,min(far.x,min(far.y,far.z)));
 // Short side views cross much less volume than a view up the plume.
 let samples=i32(clamp(ceil(segment*4.),9.,24.));
 let dt=segment/f32(samples);
 let b=g.power.z;
 let time=g.eye.w;
 let phase=f.side*2.41+time*8.1;
 var color=vec3f(0.);
 for(var i=0;i<samples;i++){
    let p=f.q+v*(f32(i)+.5)*dt;
    let u=p.z/(2.*sz.z);
    let phase_z=p.z*4.3-phase;
    let bend=vec2f(sin(phase_z*.53),cos(phase_z*.77))*u*u*.115;
    let baseRadius=length(p.xy);
    if baseRadius>.99 {continue;}
    let noiseA=noise3(vec3f(p.xy*6.4,p.z*1.96-time*8.)+f.side*6.);
    let rad=(p.xy+bend)/vec2f(.65-.225*u,.197+.20*u);
    let r=mix(max(abs(rad.x),abs(rad.y)),length(rad),smoothstep(0.,.48,u));
    let pulse=.72+.28*cos(p.z*5.1+.22*sin(phase)+p.z*p.z*.32);
    let d=r+(.11+.43*u)*(noiseA-.5);
    let core=1.-smoothstep(.07,.72*pulse,d);
    let fringe=1.-smoothstep(.53,1.18,d);
    let streak=noise(vec2f(p.x*14.+p.z*.21,p.y*16.+phase*.41));
    let decay=(1.-smoothstep(.04,1.,u))*(.39+.91*noiseA)*(.59+.82*streak);
    let fire=mix(vec3f(1.,.182,.026),vec3f(.59,.18,.27),smoothstep(.09,.72,u));
    let glints=1.-smoothstep(.032,.24,abs(d-.71*pulse));
    let light=fire*(fringe*.19+.24*glints*pulse)+vec3f(1.,.72,.43)*core*pulse;
    color+=light*decay*dt;
 }
 let scale=select(.262,1.22,at_night());
 return vec4f(1.-exp(-color*b*scale),0.);
}
@fragment fn spray_fs(v:Particle)->@location(0) vec4f{
 let r=dot(v.uv,v.uv);
 if r>=1.{discard;}
 var density=(1.-r)*(1.-r);
 if v.brush.x>.5{density*=smoothstep(.29,.78,fbm(v.uv*4.+v.brush.y));}
 return vec4f(v.tint.rgb,sat(v.tint.a*density));
}
// One strip per flight tick. Adjacent edges share the same world-space phase.
struct Crest{@builtin(position) pos:vec4f,@location(0) st:vec3f,@location(1) amp:vec2f}
@vertex fn crest_vs(prev:TrailIn,@location(3) anchor:vec4f,@location(4) track:vec4f,@location(5) flow:vec4f,@builtin(vertex_index) vid:u32)->Crest{
 let uv=corner(vid%6u)*.5+.5;
 if anchor.w-prev.anchor.w!=1.{return Crest(vec4f(0.,0.,-1.,1.),vec3f(0.),vec2f(0.));}
 let v=TrailIn(select(prev.anchor,anchor,uv.y>.5),select(prev.track,track,uv.y>.5),select(prev.flow,flow,uv.y>.5));
 let sign_x=select(-1.,1.,vid>=72u);
 let force=select(v.flow.x,v.flow.y,sign_x>0.);
 let t=(f32((vid/6u)%12u)+uv.x)/12.;
 let age=g.eye.w-v.track.w;
 let ph=v.anchor.w;
 let pulse=.88+.189*sin(ph*.62+sign_x*1.4)+.096*cos(ph*1.7+sign_x);
 let K=sqrt(sat(force*1.35))*pulse;
 let lift=smoothstep(.0,.106,age)*(1.-smoothstep(.21,.63,age))*K;
 let curve=t*2.47+age*1.5;
 let r=3.4+age*30.*K+sin(ph*.41)*.47+lift*(2.08*sin(curve*1.65)+1.62*t);
 let right=vec2f(-v.track.y,v.track.x);
 let xz=v.anchor.xz+right*(sign_x*r+v.flow.z*age*9.);
 let level=ocean(xz+g.origin.xz,0.).x;
 let y=level-.3+lift*2.28*(1.-cos(curve))*v.flow.w;
 let pos=g.vp*vec4f(xz.x,v.anchor.y+y,xz.y,1.);
 return Crest(pos,vec3f(ph*.48,t,age),vec2f(lift,force));
}
@fragment fn crest_fs(v:Crest)->@location(0) vec4f{
 let n=fbm(v.st.xy*vec2f(.81,5.71));
 let t=v.st.y;
 let k=1.-smoothstep(.72,1.15,t+.38*(.48-n));
 let white=smoothstep(.1,.78,t)*(.28+.8*n);
 let sunlight=select(sat(dot(normalize(vec3f(.23,1.,t-.4)),g.sun.xyz)),0.,no_direct_sun() && !at_night());
 let thin=smoothstep(.53,.99,t);
 let backlit=mix(vec3f(.263,.418,.476),vec3f(.84,.897,.916)*sunColor(),.45+.51*sunlight);
 let c=mix(vec3f(.022,.167,.232),backlit,white)+thin*vec3f(.049,.068,.076);
 let a=v.amp.x*(.075+.59*smoothstep(.37,.75,n))*k*smoothstep(.0,.19,t);
 return vec4f(c*select(1.,.11,at_night()),a);
}

// Camera-facing red obstruction lights. Phase is shared by a building's
// corners. Lamp time is replay time so pause, seek and replay stay identical.
@vertex fn obstruction_vs(@location(0) lamp:vec4f,@builtin(vertex_index) vid:u32)->Particle{
 let centre=lamp.xyz+vec3f(0.,1.07,0.)-g.origin.xyz;
 let d=length(centre-g.eye.xyz);
 let phase=fract(g.eye.w*.72+lamp.w);
 let flash=1.-smoothstep(.055,.17,abs(phase-.5));
 let energy=select(mix(.39,.085,g.sun.w)+flash,.114+.66*flash,at_night());
 let fade=1.-smoothstep(2100.,4350.,d);
 let clip=g.vp*vec4f(centre,1.);
 let f=length(vec3f(g.vp[0].y,g.vp[1].y,g.vp[2].y));
 let radius=max(.54,clip.w*select(mix(15.,10.,g.sun.w),8.,at_night())/(f*g.size.y));
 return billboard(centre,corner(vid),vec2f(radius),0.,vec4f(1.,.016,.004,energy*fade),vec2f(flash,0.));
}
@fragment fn obstruction_fs(v:Particle)->@location(0) vec4f{
 let r=dot(v.uv,v.uv);
 let core=exp(-19.*r);
 let halo=exp(-5.3*r);
 let alpha=sat((1.62*core+.39*halo)*v.tint.a);
 return vec4f(v.tint.rgb+vec3f(0.,.145,.042)*core*v.brush.x,alpha);
}
