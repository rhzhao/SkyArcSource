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

export class SeaPass{
  samples=Array.from({length:passNodes},()=>new T.Vector4())
  bounds=new T.Vector4()
  count=0
  constructor(ground){
    this.ground=ground
    this.uniforms={uFlightTrack:{value:this.samples},uTrackBounds:{value:this.bounds},uTracks:{value:0}}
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
    const points=this.samples
    if(!this.count){
      points[1].set(x,z,time,power);this.count=2
    }else{
      // Emit on a fixed clock. A 30 Hz and a 120 Hz device create the same
      // track, even if several samples fall inside a long render frame.
      while(time-points[1].z>=.09){
        const at=points[1].z+.09
        for(let i=Math.min(passNodes-1,this.count);i>1;i--)points[i].copy(points[i-1])
        const f=(at-prev.t)/(time-prev.t)
        points[1].set(prev.x+(x-prev.x)*f,prev.z+(z-prev.z)*f,at,prev.power+(power-prev.power)*f)
        this.count=Math.min(passNodes,this.count+1)
      }
    }
    points[0].set(x,z,time,power)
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

// Return displacement, gradient, whitewater. A pressure trough under the
// flight path is bounded by two travelling ridges. Short-lived foam follows
// the *history* of the pass. Apply identical displacement to mesh and light.
export const passGLSL=`
uniform vec4 uFlightTrack[${passNodes}],uTrackBounds;
uniform int uTracks;
vec4 seaPass(vec2 q,float t){
  if(uTracks<2||any(lessThan(q,uTrackBounds.xy))||any(greaterThan(q,uTrackBounds.zw)))return vec4(0.);
  vec2 side=vec2(0.);
  float best=3900.,age=0.,force=0.;
  vec4 a=uFlightTrack[0];
  for(int i=1;i<${passNodes};i++){
    if(i>=uTracks)break;
    vec4 b=uFlightTrack[i];
    vec2 line=b.xy-a.xy;
    float f=clamp(dot(q-a.xy,line)/max(.0001,dot(line,line)),0.,1.);
    vec4 point=mix(a,b,f);
    vec2 r=q-point.xy;
    float d=dot(r,r);
    if(d<best){
      side=r;best=d;force=point.w;age=t-point.z;
    }
    a=b;
  }
  if(force<=.0001||age>=${passLife})return vec4(0.);
  float r=sqrt(best);
  float strength=force*(1.-smoothstep(.04,${passLife},age));
  float spread=3.5+age*(7.1+force*8.);
  spread+=.64*sin(dot(q,vec2(.38,.22))+.99*age)+.28*cos(.81*q.x-.49*q.y-age*1.9);
  float width=2.88+age*1.84;
  float s=(r-spread)/width;
  float crest=exp(-s*s),dip=exp(-best/(width*width*2.1));
  float h=strength*(1.43*crest-.78*dip);
  float grad=strength*(-2.86*s*crest/width+1.56*r*dip/(width*width*2.1));
  float white=strength*(1.67*crest+.59*dip+.59*exp(-.18*s*s));
  return vec4(h,grad*side/max(.12,r),white);
}
`

// CPU emission positions for droplets. Interpolate the actual track so
// even a long frame crosses every strip of sea. The camera never emits.
export function emitPass(pass,time,emit){
  const list=pass.samples
  for(let i=1;i<pass.count;i++){
    const a=list[i-1],b=list[i]
    if(time-a.z>1.44||Math.max(a.w,b.w)<.001)continue
    const dx=b.x-a.x,dz=b.y-a.y,len=Math.hypot(dx,dz)
    if(len<.001)continue
    const n=Math.ceil(len/1.8)
    for(let j=0;j<n;j++){
      const f=(j+.5)/n,x=a.x+dx*f,z=a.y+dz*f,t=a.z+(b.z-a.z)*f
      const force=a.w+(b.w-a.w)*f
      if(force<.001||pass.ground(x,z)>-.45)continue
      const height=seaScale*swellHeight(x,z,t)
      for(const k of [-1,1]){
        const nx=k*dz/len,nz=-k*dx/len
        const u=x+nx*3.82,v=z+nz*3.82
        if(pass.ground(u,v)<-.36)emit(u,v,height,nx,nz,t,force)
      }
    }
  }
}

