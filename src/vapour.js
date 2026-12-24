import * as T from 'three'
import {Wake} from './wake.js'
import {clamp} from './physics.js'

function smooth(a,b,v){
  const t=clamp((v-a)/(b-a))
  return t*t*(3-2*t)
}
// The visible pressure condensation and the optical shock are independent.
// All envelope widths below are art direction for this fictional game.
export function flowState(f,cover,cloud,out={}){
  const m=f.mach
  const moisture=[.18,.79,.94][cover]
  out.moisture=clamp(moisture+(1-moisture)*cloud)
  const airflow=(f.ground?0:1)*smooth(42,98,f.speed)
  const wet=smooth(.24,.93,out.moisture)
  const alpha=Math.abs(f.aoa),skid=Math.abs(f.slip||0)
  const load=Math.max(smooth(1.33,5.1,Math.abs(f.load)),smooth(.069,.247,alpha))
  const attached=airflow*(1-smooth(.53,1.38,alpha))*(1-smooth(.25,1.25,skid))
  out.wing=wet*attached*Math.max(load,.39*cloud)
  out.cone=wet*attached*smooth(.88,.982,m)*(1-smooth(1.018,1.116,m))
  out.shock=attached*smooth(1,1.035,m)
  out.slope=Math.sqrt(Math.max(0,m*m-1))
  return out
}
function field(){
  const n=32,values=new Uint8Array(n**3)
  let seed=928234
  for(let i=0;i<values.length;i++){
    seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5
    values[i]=seed&255
  }
  const t=new T.Data3DTexture(values,n,n,n)
  t.wrapS=t.wrapT=t.wrapR=T.RepeatWrapping
  t.format=T.RedFormat;t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true
  return t
}
// View-dependent volume integration in aircraft coordinates. The proxy is
// shrunk vertically for only wing condensation. No camera-facing textures.
const vertex=`
uniform vec3 extents;
varying vec3 eye,entry;
void main(){
  entry=position*extents;
  eye=(cameraPosition-modelMatrix[3].xyz)*mat3(modelMatrix);
  gl_Position=projectionMatrix*modelViewMatrix*vec4(entry,1.);
}`
const fragment=`
uniform vec3 extents,amount;
uniform float polarity;
uniform highp sampler3D eddies;
varying vec3 eye,entry;
// A conservative occluder for the cabin, body and twin rear fairings.
// Prevent mist on the far side from appearing over the nose and exhaust.
float hull(vec3 d,vec3 centre,vec3 size){
  vec3 o=(eye-centre)/size,rd=d/size;
  float a=dot(rd,rd),b=dot(o,rd),det=b*b-a*(dot(o,o)-1.);
  return det>0.?(-b-sqrt(det))/a:1e4;
}
void main(){
  vec3 d=normalize(entry-eye);
  vec3 outT=(mix(-extents,extents,step(vec3(0.),d))-eye)/(d+vec3(1e-10));
  float start=length(entry-eye);
  float end=min(outT.x,min(outT.y,outT.z));
  end=min(end,hull(d,vec3(0.,.15,-.8),vec3(1.35,.82,7.25)));
  end=min(end,hull(d,vec3(0.,.52,-3.22),vec3(.69,1.2,2.8)));
  end=min(end,hull(d,vec3(1.,0.,3.55),vec3(.89,.746,4.14)));
  end=min(end,hull(d,vec3(-1.,0.,3.55),vec3(.89,.746,4.14)));
  if(end<=start)discard;
  float steps=uLow>.5?13.:26.;
  float stride=(end-start)/steps;
  float rnd=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
  vec3 pos=entry+d*stride*(.30+.40*rnd);
  float trans=1.,sun=0.;
  for(int i=0;i<26;i++){
    if(float(i)>=steps||trans<.028)break;
    vec3 p=pos;
    pos+=d*stride;
    float x=abs(p.x),z=p.z;
    float radius=length(p.xy*vec2(1.,1.085));
    float broad=0.;
    // A hollow flared condensation envelope behind the canopy. Thins
    // through the wake, with a smaller collar over the canopy brow.
    if(amount.x>.003){
      float front=-3.05+.71*radius+.041*radius*radius;
      float back=3.25+.46*radius;
      float sheet=smoothstep(-.62,.27,z-front)*(1.-smoothstep(back-1.85,back+.3,z));
      float body=(1.-smoothstep(6.95,9.68,radius))*smoothstep(1.1,2.12,radius);
      float collar=1.-smoothstep(.22,1.,length((p-vec3(0.,1.28,-4.23))/vec3(1.81,1.16,1.03)));
      broad=amount.x*(sheet*body*(1.32-.71*smoothstep(front,max(front+.01,back),z))+.6*collar);
    }
    if(amount.y>.004){
      // Swept leading and trailing edge functions from arc.mesh.
      float span=sat((x-1.04)/6.94);
      float lead=-4.30+5.97*span,tail=4.52-1.03*span;
      float chord=sat((z-lead)/(tail-lead));
      float upper=.14-.32*span+polarity*(.12+.22*(1.-span));
      float height=(p.y-upper)*polarity;
      float core=.24+(.44+.42*amount.y)*sin(chord*2.54)*(1.-.6*span);
      float thick=.34+smoothstep(0.,.75,chord)*(1.25-.64*span);
      float spanMask=smoothstep(.79,1.98,x)*(1.-smoothstep(6.45,8.11,x));
      float w=smoothstep(lead-.44,lead+.28,z)*(1.-smoothstep(tail-1.1,tail+2.55,z));
      float cap=(1.-smoothstep(.16,1.,abs(height-core)/thick))*smoothstep(-.05,.22,height);
      broad+=amount.y*spanMask*w*cap*1.89;
    }
    if(broad<.003)continue;
    vec3 uvw=(p-vec3(0.,0.,uTime*9.2))*.067;
    float n=textureLod(eddies,uvw,0.).r;
    if(uLow<.5)n=.72*n+.28*textureLod(eddies,uvw*2.41+.088*uTime,0.).r;
    float rho=max(0.,broad*(.21+1.57*n)+.23*(n-.55));
    float a=1.-exp(-rho*stride*.309);
    float illum=sat(.50+.062*p.y+.3*(n-.5)+.10*p.x);
    sun+=trans*a*illum;
    trans*=1.-a;
  }
  float opacity=1.-trans;
  if(opacity<.006)discard;
  vec3 shade=mix(vec3(.57,.664,.761),vec3(1.15,1.13,1.10),sat(sun/opacity+.12));
  shade+=vec3(.093,.069,.03)*uWarm*opacity;
  gl_FragColor=vec4(shade,opacity*.94);
}`
// Two actual swept cone surfaces. Their slope changes with Mach. In the
// detailed preset, sample the already-rendered scene to refract the view.
const shockVertex=`
uniform float slope;
uniform mat3 stream;
varying vec3 viewNormal,worldPoint;
varying float r;
void main(){
  vec3 p=position;
  r=uv.y;
  p=vec3(0.,0.,position.z)+stream*vec3(position.xy,length(position.xy)*slope);
  vec3 radial=normalize(vec3(position.xy,0.));
  viewNormal=normalMatrix*stream*normalize(vec3(radial.xy*slope,-1.));
  worldPoint=(modelMatrix*vec4(p,1.)).xyz;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
}`
const shockFragment=`
uniform sampler2D background;
uniform vec2 resolution;
uniform float strength;
varying vec3 viewNormal,worldPoint;
varying float r;
void main(){
  vec3 n=normalize(viewNormal);
  vec3 eyeDir=normalize(mat3(viewMatrix)*(worldPoint-cameraPosition));
  float facing=dot(n,eyeDir);
  float edge=1.-smoothstep(.015,.28,abs(facing));
  float weight=smoothstep(.02,.20,r)*(1.-smoothstep(.56,1.,r))*strength;
  if(weight<.001)discard;
  vec2 delta=normalize(n.xy+vec2(.0001))*sign(facing)*(.7+2.65*edge);
  float lip=(.021+.155*edge)*sign(facing);
  if(uLow>.5){
    gl_FragColor=vec4(lip>0.?vec3(1.):vec3(.21,.28,.34),weight*(.029+.13*edge));
  }else{
    vec2 uv=(gl_FragCoord.xy+delta*weight)/resolution;
    vec3 shifted=texture2D(background,uv).rgb;
    gl_FragColor=vec4(shifted+lip*weight,weight*(.58+.38*edge));
  }
}`
function waveGeometry(){
  const pos=[],ix=[],uv=[]
  for(const [z,width] of [[-10.35,19],[4.38,11.4]]){
    const base=pos.length/3
    for(let i=0;i<=84;i++){
      const a=i*Math.PI/42
      for(const k of [.001,1]){
        pos.push(Math.sin(a)*k*width,Math.cos(a)*k*width,z)
        uv.push(i/84,k)
      }
      if(i){const j=base+i*2;ix.push(j-2,j-1,j,j,j-1,j+1)}
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  g.setIndex(ix)
  return g
}

export class Atmospherics{
  scene=new T.Scene()
  tail=new T.Vector3(0,0,1)
  relative=new T.Vector3()
  tilt=new T.Quaternion()
  basis=new T.Matrix4()
  flow={};label='';amount=new T.Vector3()
  constructor(scene,light,root){
    this.u=light.u
    this.wake=new Wake(scene,light)
    const options={transparent:true,depthWrite:false,side:T.FrontSide}
    this.extents=new T.Vector3(10.9,10,8)
    this.fog=new T.Mesh(new T.BoxGeometry(2,2,2),light.material(vertex,fragment,{
      extents:{value:this.extents},amount:{value:this.amount},polarity:{value:1},eddies:{value:field()}
    },options))
    this.fog.frustumCulled=false;this.fog.renderOrder=10
    root.add(this.fog)
    this.optics={stream:{value:new T.Matrix3()},strength:{value:0},slope:{value:0},resolution:{value:new T.Vector2()},background:{value:null}}
    this.wave=new T.Mesh(waveGeometry(),light.material(shockVertex,shockFragment,this.optics,{...options,side:T.DoubleSide,forceSinglePass:true}))
    this.wave.frustumCulled=false
    this.scene.add(this.wave)
    this.reset()
  }
  release(){
    const texture=this.optics.background
    if(texture.value){texture.value.dispose();texture.value=null}
  }
  reset(){
    this.release()
    this.wake.reset()
    this.cloudUntil=-1;this.amount.setScalar(0);this.label='';this.fog.visible=this.wave.visible=false
    this.u.uFlow.value.set(0,0,0,0)
  }
  update(f,h,low,cloud,weather,active,cockpit){
    if(!active){if(this.active)this.reset();this.active=false;return}
    this.active=true
    const flow=flowState(f,weather,cloud,this.flow)
    const e=1-Math.exp(-h*11)
    this.amount.x+=(flow.cone-this.amount.x)*e
    this.amount.y+=(flow.wing-this.amount.y)*e
    // Suppress rapid HUD flicker through the small voids in the cloud.
    // Rendering still samples the instantaneous density.
    if(cloud>.16)this.cloudUntil=f.time+.27
    this.label=weather>0&&f.time<this.cloudUntil?'穿云':this.amount.x>.24?'凝结云':this.amount.y>.28?'翼面凝结':f.mach>=1?'超音速':''
    this.extents.y=this.amount.x>.004?10:3.2
    this.fog.visible=!cockpit&&(this.amount.x>.004||this.amount.y>.004)
    this.fog.material.uniforms.polarity.value=f.load<0?-1:1
    this.optics.strength.value=flow.shock
    this.optics.slope.value=flow.slope
    this.wave.visible=!cockpit&&flow.shock>.006
    if(this.wave.visible){
      // Follow the relative wind while keeping both origins on the airframe.
      this.relative.copy(f.v).negate().applyQuaternion(f.inverse).normalize()
      this.tilt.setFromUnitVectors(this.tail,this.relative)
      this.optics.stream.value.setFromMatrix4(this.basis.makeRotationFromQuaternion(this.tilt))
      this.wave.quaternion.copy(f.q);this.wave.position.copy(f.p)
    }
    if(low||!this.wave.visible)this.release()
    this.u.uFlow.value.set(-f.v.x,-f.v.y,-f.v.z,0).normalize().w=cloud
    this.wake.update(f,h,low,cloud,flow.moisture,!cockpit)
  }
  refract(renderer,camera){
    if(!this.wave.visible)return
    const a=this.optics
    if(!this.u.uLow.value){
      const v=renderer.getDrawingBufferSize(a.resolution.value)
      const old=a.background.value
      if(!old||old.image.width!==v.x||old.image.height!==v.y){
        old?.dispose()
        const t=new T.FramebufferTexture(v.x,v.y)
        t.minFilter=t.magFilter=T.LinearFilter
        a.background.value=t
      }
      renderer.copyFramebufferToTexture(a.background.value)
    }
    renderer.autoClear=false
    renderer.render(this.scene,camera)
    renderer.autoClear=true
  }
}
