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
@vertex fn spray_vs(v:TrailIn,@builtin(vertex_index) vid:u32)->Particle{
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
   height=(.27+height*.75+4.12*b*age);
   side+=age*(4.*d-2.);
   dim=vec2f(1.23+age*4.85,1.2+age*3.);
   alpha*=.21*(1.-smoothstep(.065,2.35,age))*exp(-age*1.74);
 }
 let drift=v.track.xy*(c*5.6-2.8+age*(7.+5.*d))+u*(side*sign_x+v.flow.z*age*8.);
 let p=v.anchor.xyz+vec3f(drift.x,height+(a-.5)*.63,drift.y);
 if alpha<.001||height< -.3||age>2.44{alpha=0.;dim=vec2f(0.);}
 return billboard(p,corner(vid%6u),dim,spin,vec4f(mix(vec3f(.633,.77,.89),vec3f(.99,.933,.806),sat(height*.15)),alpha),vec2f(detail,c*27.));
}
@vertex fn plume_vs(@builtin(vertex_index) vid:u32)->Particle{
 let j=vid/6u;
 let z=f32(j/2u)/40.;
 let s=select(-1.,1.,j%2u==1u);
 let b=g.power.z;
 let p=vec3f(s,0.,7.09+z*(.9+7.*b));
 let size=.65*(1.-z*.88)+.026*sin(34.*z-g.eye.w*40.);
 let tint=mix(vec3f(1.,.32,.076),vec3f(.27,.44,.99),smoothstep(.0,.78,z));
 let a=(1.-z)*(.007*g.power.y+.43*b*(.63+.28*sin(z*39.+g.eye.w*9.)));
 return billboard((g.body*vec4f(p,1.)).xyz,corner(vid%6u),vec2f(size),0.,vec4f(tint,a),vec2f(0.));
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
 let c=mix(vec3f(.022,.167,.232),vec3f(.855,.922,.92),white);
 let a=v.amp.x*(.075+.59*smoothstep(.37,.75,n))*k*smoothstep(.0,.19,t);
 return vec4f(c,a);
}
