import * as T from 'three'
import {swellHeight,seaScale} from './swells.js'

// A short world-space record, including dry samples. It can curve or end
// when the aircraft climbs. Never extend a line back from the current yaw.
export const passLife=2.45,passNodes=32,threshold=20
const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t)
export function sprayPower(height,speed,bed){
  if(height<0||height>=threshold||speed<=0||bed>=0)return 0
  const closeness=1-height/threshold
  return closeness*(.62+.38*closeness)*(1-Math.exp(-((speed/179)**1.6)))*smooth(-bed/2.1)
}

// Signed in the ground-track frame. Transform the span into this frame
// before resolving wing clearance, including inverted and sideways flight.
// z is signed cross-flow to the right, w scales the vertical impulse.
export function sprayFlow({q,v,p},speed,power,out=new T.Vector4()){
  if(!power||!speed)return out.set(0,0,0,1)
  const {x,y,z,w}=q||{x:0,y:0,z:0,w:1}
  const spanX=1-2*(y*y+z*z),spanZ=2*(x*z-w*y),spanY=2*(x*y+w*z)
  const forwardY=2*(x*w-y*z)
  const rightX=-v.z/speed,rightZ=v.x/speed
  const span=spanX*rightX+spanZ*rightZ
  const slip=rightX*(-2*(x*z+w*y))+rightZ*(2*(x*x+y*y)-1)
  const bank=spanY*Math.tanh(3*span)
  const sink=Math.tanh(-(v.y||0)/24)
  const load=1+.38*forwardY+.36*sink-.16*spanY*spanY
  const gain=power*(1+.19*sink+.21*forwardY)
  // The outer wing loses influence near the upper edge of the 20 m layer.
  const diff=Math.tanh(7.8*bank/(4.6+.26*p.y))*.92
  return out.set(Math.min(1,gain*(1+diff)),Math.min(1,gain*(1-diff)),slip,Math.max(.42,load))
}
export class SeaPass{
  flow=Array.from({length:passNodes},()=>new T.Vector4())
  previousFlow=new T.Vector4()
  samples=Array.from({length:passNodes},()=>new T.Vector4())
  bounds=new T.Vector4()
  count=0
  constructor(ground){
    this.ground=ground
    this.uniforms={uFlightTrack:{value:this.samples},uPassFlow:{value:this.flow},uTrackBounds:{value:this.bounds},uTracks:{value:0}}
  }
  clear(){
    this.uniforms.uTracks.value=this.count=0
    this.previous=null
  }
  tick(time,flight){
    if(!flight){this.clear();return}
    const {x,y,z}=flight.p,v=flight.v
    const speed=Math.hypot(v.x,v.z)
    const power=flight.ended?0:sprayPower(y,speed,this.ground(x,z))
    const prev=this.previous
    if(prev){
      const dt=time-prev.t,step=Math.hypot(x-prev.x,z-prev.z)
      if(dt<0||dt>.45||step>15+dt*(speed+45))this.clear()
      else if(dt===0)return
    }
    if(!power&&!this.count)return
    const points=this.samples,flow=this.flow
    sprayFlow(flight,speed,power,flow[0])
    if(!this.count){
      flow[1].copy(flow[0]);points[1].set(x,z,time,power);this.count=2
    }else{
      // Emit on a fixed clock. A 30 Hz and a 120 Hz device create the same
      // track, even if several samples fall inside a long render frame.
      while(time-points[1].z>=.09){
        const at=points[1].z+.09
        for(let i=Math.min(passNodes-1,this.count);i>1;i--){points[i].copy(points[i-1]);flow[i].copy(flow[i-1])}
        const f=(at-prev.t)/(time-prev.t)
        flow[1].lerpVectors(this.previousFlow,flow[0],f)
        points[1].set(prev.x+(x-prev.x)*f,prev.z+(z-prev.z)*f,at,prev.power+(power-prev.power)*f)
        this.count=Math.min(passNodes,this.count+1)
      }
    }
    points[0].set(x,z,time,power)
    this.previousFlow.copy(flow[0])
    this.previous={x,z,t:time,power}
    while(this.count>2&&time-points[this.count-2].z>passLife)this.count--
    let a=Infinity,b=Infinity,c=-Infinity,d=-Infinity,peak=0
    for(let i=0;i<this.count;i++){
      const s=points[i]
      a=Math.min(a,s.x);b=Math.min(b,s.y);c=Math.max(c,s.x);d=Math.max(d,s.y)
      if(time-s.z<passLife)peak=Math.max(peak,s.w)
    }
    if(!peak){this.clear();return}
    this.bounds.set(a-62,b-62,c+62,d+62)
    this.uniforms.uTracks.value=this.count
  }
}

// A short pressure patch rolls into scattered capillary creases. Most of
// the whiteness travels in the air, not along two lines on the surface.
export const passGLSL=`
uniform vec4 uFlightTrack[${passNodes}],uPassFlow[${passNodes}],uTrackBounds;
uniform int uTracks;
vec4 seaPass(vec2 q,float t){
  if(uTracks<2||any(lessThan(q,uTrackBounds.xy))||any(greaterThan(q,uTrackBounds.zw)))return vec4(0.);
  vec2 offset=vec2(0.);
  float best=3900.,age=0.,force=0.;
  vec4 a=uFlightTrack[0];
  for(int i=1;i<${passNodes};i++){
    if(i>=uTracks||t-a.z>.93)break;
    vec4 b=uFlightTrack[i];
    vec2 line=b.xy-a.xy;
    float f=clamp(dot(q-a.xy,line)/max(.0001,dot(line,line)),0.,1.);
    vec4 point=mix(a,b,f);
    vec2 r=q-point.xy;
    float d=dot(r,r);
    if(d<best){
      vec4 flow=mix(uPassFlow[i-1],uPassFlow[i],f);
      float lateral=dot(r,vec2(-line.y,line.x))*inversesqrt(max(.001,dot(line,line)));
      offset=r;best=d;age=t-point.z;
      force=mix(flow.y,flow.x,smoothstep(-3.,3.,lateral));
    }
    a=b;
  }
  if(force<=.0001||age>=.93)return vec4(0.);
  float strength=force*(1.-smoothstep(.04,.93,age));
  vec2 phase=vec2(dot(q,vec2(.93,.53)),dot(q,vec2(-.46,1.38)))+age*vec2(-7.,4.);
  vec2 s=sin(phase),c=cos(phase);
  vec2 warp=vec2(dot(q,vec2(.37,-.71)),dot(q,vec2(.22,.17)))+age*vec2(5.,-8.);
  float ripple=s.x*s.y*.61+.39*sin(warp.x)*cos(warp.y);
  vec2 slope=c.x*s.y*vec2(.93,.53)+s.x*c.y*vec2(-.46,1.38);
  slope=.61*slope+.39*(cos(warp.x)*cos(warp.y)*vec2(.37,-.71)-sin(warp.x)*sin(warp.y)*vec2(.22,.17));
  float width=1./(32.+210.*age),r=best*width;
  float patchFalloff=strength*exp(-r);
  float shape=1.24*r-.93+.46*ripple;
  vec2 grad=patchFalloff*(2.*width*offset*(1.24-shape)+.46*slope);
  float white=patchFalloff*(.13+.56*smoothstep(.1,.91,ripple))*(1.-smoothstep(.08,.42,age));
  return vec4(patchFalloff*shape,grad,white);
}
`

// Birth times lie on an absolute clock, including the newest incomplete
// segment. A longer frame fills missed births without moving older spray.
export function emitPass(pass,time,emit){
  const list=pass.samples,rate=400/3
  for(let i=1;i<pass.count;i++){
    const a=list[i-1],b=list[i],l=pass.flow[i-1],r=pass.flow[i]
    if(time-a.z>2.12||Math.max(a.w,b.w)<.001)continue
    const dx=b.x-a.x,dz=b.y-a.y,len=Math.hypot(dx,dz)
    if(len<.001||a.z<=b.z)continue
    for(let j=Math.floor(a.z*rate+1e-7);j>b.z*rate+1e-7;j--){
      const t=j/rate,f=(a.z-t)/(a.z-b.z),x=a.x+dx*f,z=a.y+dz*f
      if(time-t>2.12||pass.ground(x,z)>-.45)continue
      for(let k=-1;k<=1;k+=2){
        const force=k===1?l.x+(r.x-l.x)*f:l.y+(r.y-l.y)*f
        if(force<.001)continue
        // b is older than a. The stored segment points aft. k=+1
        // must be port in both the shader and the particle emitter.
        const nx=-k*dz/len,nz=k*dx/len
        const seed=(j*73+13*k+1021)%1021
        const pulse=.79+.37*Math.sin(.34*j+k*2.4)+.19*Math.cos(.81*j-.5*k)
        const spread=1.78+2.23*pulse+1.07*Math.sin(j*2.81)
        const u=x+nx*spread,v=z+nz*spread
        if(pass.ground(u,v)>=-.36)continue
        const h=seaScale*swellHeight(u,v,t)
        const cross=-k*(l.z+(r.z-l.z)*f)
        emit(u,v,h,nx,nz,t,force,seed,pulse,cross,l.w+(r.w-l.w)*f,k)
      }
    }
  }
}
