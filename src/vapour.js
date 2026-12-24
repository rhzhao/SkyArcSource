import {field,vertex,fragment} from './condensation.js'
import * as T from 'three'
import {MistPulse} from './mistPulse.js'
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
  pulse=new MistPulse()
  surge=new T.Vector4()
  flow={};label='';amount=new T.Vector3()
  constructor(scene,light,root){
    this.u=light.u
    this.wake=new Wake(scene,light)
    const options={transparent:true,depthWrite:false,side:T.FrontSide}
    const stream={value:new T.Matrix3()}
    this.weather=new T.Vector4()
    this.extents=new T.Vector3(10,9.85,6.98)
    this.fog=new T.Mesh(new T.BoxGeometry(2,2,2),light.material(vertex,fragment,{
      extents:{value:this.extents},amount:{value:this.amount},weather:{value:this.weather},
      surge:{value:this.surge},stream,polarity:{value:1},eddies:{value:field()}
    },options))
    this.fog.frustumCulled=false;this.fog.renderOrder=10
    root.add(this.fog)
    this.optics={stream,strength:{value:0},slope:{value:0},resolution:{value:new T.Vector2()},background:{value:null}}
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
    this.wake.reset();this.pulse.reset()
    this.surge.setScalar(0)
    this.weather.set(0,0,0,0)
    this.optics.stream.value.identity()
    this.cloudUntil=-1;this.amount.setScalar(0);this.label='';this.fog.visible=this.wave.visible=false
    this.u.uFlow.value.set(0,0,0,0)
  }
  update(f,h,low,cloud,weather,active,cockpit){
    if(!active){if(this.active)this.reset();this.active=false;return}
    this.active=true
    const flow=flowState(f,weather,cloud,this.flow)
    const pulse=this.pulse
    const advance=pulse.last<0?0:clamp(f.time-pulse.last,0,.125)
    pulse.update(f,flow)
    this.surge.set(Math.min(1.1,pulse.age),pulse.breakup,pulse.shed,pulse.phase)
    // Drive the lip and the trailing shreds from the same clock as the wake.
    const e=1-Math.exp(-h*11)
    this.amount.x=pulse.strength
    this.amount.y+=(flow.wing-this.amount.y)*e
    // Suppress rapid HUD flicker through the small voids in the cloud.
    // Rendering still samples the instantaneous density.
    if(cloud>.16)this.cloudUntil=f.time+.27
    this.label=weather>0&&f.time<this.cloudUntil?'穿云':this.amount.x>.24?'凝结云':this.amount.y>.28?'翼面凝结':f.mach>=1?'超音速':''
    // Keep the flight cue timing independent from the optical thickness.
    // Thin dry air erodes the bell faster. Carry the noise continuously
    // through changing speed, without advancing it when the game pauses.
    const w=this.weather
    w.x=flow.moisture
    w.y=(.68+.43*w.x)*(1.05-.38*smooth(3800,10300,f.p.y))
    w.z=smooth(.89,1.12,f.mach)-.5
    w.w+=advance*(.36+.002*f.speed)
    this.extents.y=this.amount.x>.004?9.85:3.2
    this.fog.visible=!cockpit&&(this.amount.x>.004||this.amount.y>.004)
    this.fog.material.uniforms.polarity.value=f.load<0?-1:1
    this.optics.strength.value=flow.shock
    this.optics.slope.value=flow.slope
    this.wave.visible=!cockpit&&flow.shock>.006
    if(this.wave.visible||this.fog.visible){
      // Follow the relative wind while keeping both origins on the airframe.
      this.relative.copy(f.v).negate().applyQuaternion(f.inverse).normalize()
      this.tilt.setFromUnitVectors(this.tail,this.relative)
      this.optics.stream.value.setFromMatrix4(this.basis.makeRotationFromQuaternion(this.tilt))
      if(this.wave.visible){
        this.wave.quaternion.copy(f.q);this.wave.position.copy(f.p)
      }
    }
    if(low||!this.wave.visible)this.release()
    this.u.uFlow.value.set(-f.v.x,-f.v.y,-f.v.z,0).normalize().w=cloud
    this.wake.update(f,h,low,cloud,flow.moisture,!cockpit,pulse.shed)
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
