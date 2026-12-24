import * as T from 'three'
import {emitPass} from './seaPass.js'
import {swellGLSL} from './swells.js'

// One incident phase for the offshore shoaling wave, the swash on the
// beach and impacts on a rock. A slower wave group varies the run-up.
export const surfGLSL=`
float arrival(vec2 q,float t){
  float slow=.48*t+dot(q,vec2(.039,.026));
  return t*1.36+dot(q,vec2(.017,-.029))+.97*sin(slow)+.42*cos(.087*q.x+.067*q.y-.53*t);
}
float washHeight(vec2 q,float phase){
  float set=.61+.39*sin(.018*q.x-.041*q.y-.29*phase);
  return (.22+.91*smoothstep(-.72,.97,sin(phase)))*(.76+.59*set);
}
float onshore(vec2 q,float depth,float t){
  return arrival(q,t)+.79*depth+.11*sin(dot(q,vec2(.95,.68))+.4*t);
}
`

// Instanced sprays have real three-dimensional, ballistic trajectories.
// Each quad’s apparent density drops to zero before leaving the splash.
const vertex=surfGLSL+swellGLSL+`
attribute vec4 origin,packet;
uniform float uTime;
varying vec3 vP;
varying vec2 uvSpray;
varying vec3 plumeData;
float sprayHash(float n){return fract(52.982*fract(.06711*n+.005837*n*n));}
void main(){
  float n=float(gl_InstanceID%16);
  bool jet=packet.w>=0.;
  bool rock=!jet&&origin.w>.5;
  float seed=jet?packet.z*12.1:dot(origin.xy,vec2(.021,.078));
  vec4 h=vec4(sprayHash(n+seed),sprayHash(n*2.72+seed+3.17),sprayHash(n*1.71+seed*.76+7.49),sprayHash(n*.723+seed*.23));
  vec2 dir=packet.xy,along=vec2(-dir.y,dir.x);
  float power=jet?packet.w:-packet.w;
  float phase=arrival(origin.xy,uTime);
  float t=jet?uTime-packet.z-.027*h.x:
     fract((phase+.61-h.y*.93)/6.2831853)*4.62;
  float dist=length(cameraPosition.xz-origin.xy);
  float vy=jet?(4.25+18.87*power)*(.38+.62*h.x):
           (rock?8.7+4.*power:2.9+2.85*power)*(.51+.49*h.x);
  float life=min(jet?1.46:2.36,vy*.204);
  if(t>.0&&t<life){
    float outward=jet?6.+power*(7.+10.*h.z):rock?1.+4.6*h.w:2.6+4.6*h.y;
    vec2 p=origin.xy+dir*(outward*t+.7*h.x)+along*(h.z-.5)*(jet?3.52:rock?5.6:14.);
    p+=vec2(1.75,.76)*t*t;
    float y=origin.z+vy*t-4.905*t*t;
    if(rock)y+=.18*seaHeight(origin.xy,uTime);
    float age=t/life;
    float mist=step(.59,h.w);
    float width=(.125+mist*.34+.67*h.y)*(1.+age*1.75);
    if(!jet)width*=rock?1.18:.81;
    float fade=sin(3.14159*pow(age,jet?.47:.73));
    if(jet)width*=1.37;
    float opacity=jet?(.52+2.07*power)*smoothstep(.008,.21,power):rock?.81:.61;
    plumeData=vec3(opacity*fade*(1.-smoothstep(260.,770.,dist)),mist,h.y);
    uvSpray=position.xy;
    vec3 centre=vec3(p.x,y,p.y);
    vec2 extent=position.xy*width*vec2(1.,.74+mist*.61);
    vP=centre+vec3(extent,0.)*mat3(viewMatrix);
    gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
  }else{
    gl_Position=vec4(2.,2.,2.,1.);plumeData=vec3(0.);uvSpray=vec2(0.);vP=vec3(0.);
  }
}
`
const frag=`
varying vec3 vP,plumeData;
varying vec2 uvSpray;
void main(){
  float r=dot(uvSpray,uvSpray);
  vec3 bits=texture2D(uNoise,uvSpray*.132+vec2(plumeData.z,.031*uTime)).rgb;
  float fluff=smoothstep(.23,.72,bits.r*.57+bits.g*.43);
  float fleck=smoothstep(.57,.84,bits.b)*.61;
  float halo=(1.-smoothstep(.025,1.,r))*plumeData.x;
  float opacity=halo*(.10+fluff*.56+fleck)*(.94-.31*plumeData.y);
  vec3 c=vec3(.78,.92,.978)*(.45+.64*uWarm);
  gl_FragColor=vec4(air(c,vP),min(.79,opacity));
}
`
export class Spindrift{
  places=[]
  limit=768
  constructor(scene,light){
    const g=new T.InstancedBufferGeometry(),shape=new T.PlaneGeometry(2,2)
    g.setIndex(shape.index);g.setAttribute('position',shape.attributes.position)
    const buffer=()=>new T.InstancedBufferAttribute(new Float32Array(this.limit*64),4).setUsage(T.DynamicDrawUsage)
    g.setAttribute('origin',this.from=buffer())
    g.setAttribute('packet',this.data=buffer())
    g.instanceCount=0
    const material=light.material(vertex,frag,{}, {transparent:true,depthWrite:false,side:T.FrontSide})
    this.mesh=new T.Mesh(g,material)
    this.mesh.name='Surf • breakers & flyby droplets'
    this.mesh.renderOrder=6;this.mesh.frustumCulled=false;this.mesh.visible=false
    scene.add(this.mesh)
    this.light=light
  }
  add(x,z,nx,nz,power,rock){
    this.places.push({x,z,nx,nz,power,rock})
  }
  update(eye,low,pass){
    const g=this.mesh.geometry,time=this.light.u?.uTime?.value??0
    let count=0
    const emit=(x,z,h,nx,nz,t,power,rock=0)=>{
      if(count>=this.limit)return
      const k=count++*16
      for(let i=k;i<k+16;i++){
        this.from.setXYZW(i,x,z,h,rock)
        this.data.setXYZW(i,nx,nz,t,power)
      }
    }
    if(pass&&pass.count)emitPass(pass,time,emit)
    const range=low?390:760
    if(eye.y<range){
      for(const p of this.places){
        if((p.x-eye.x)**2+(p.z-eye.z)**2+eye.y**2>range*range)continue
        emit(p.x,p.z,.13,p.nx,p.nz,0,-p.power,+p.rock)
      }
    }
    this.mesh.visible=count>0
    g.instanceCount=16*count
    if(count)for(const a of [this.from,this.data]){
      a.clearUpdateRanges();a.addUpdateRange(0,64*count);a.needsUpdate=true
    }
  }
}

