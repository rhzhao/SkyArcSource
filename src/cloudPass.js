import * as T from 'three'

// Premultiplied cloud colour plus linear ray distance. Keeping this in a
// separate scene avoids changing camera layers used by the shadow passes.
const vertex=`
varying vec2 coord;
varying vec3 look;
uniform mat4 invProjection;
void main(){
  coord=uv;
  vec3 v=(invProjection*vec4(position.xy,1.,1.)).xyz;
  look=(vec4(v,0.)*viewMatrix).xyz;
  gl_Position=vec4(position.xy,0.,1.);
}`
const fragment=`
varying vec2 coord;
varying vec3 look;
uniform sampler2D colour,rangeMap,prior,priorRange;
uniform mat4 prevVP;
uniform vec3 prevEye;
uniform float history,drift;
void main(){
  vec4 now=texture2D(colour,coord);
  if(now.a<.004)discard;
  float r=texture2D(rangeMap,coord).r*32768.;
  vec3 ray=normalize(look);
  vec3 world=cameraPosition+ray*r;
  // Reproject behind wind. Never reuse a previous pixel at an exposed
  // silhouette or close enough for the wing vortices to cross it.
  if(history>0.&&r>150.){
    vec3 old=world-vec3(drift,0.,0.);
    vec4 clip=prevVP*vec4(old,1.);
    vec2 uv=.5+.5*clip.xy/max(.001,clip.w);
    if(clip.w>0.&&all(lessThan(abs(uv-.5),vec2(.499)))){
      float diff=abs(texture2D(priorRange,uv).r*32768.-distance(old,prevEye));
      vec4 past=texture2D(prior,uv);
      float k=history*(1.-smoothstep(.03,.16,diff/r))*(1.-smoothstep(.04,.24,abs(now.a-past.a)));
      now=mix(now,clamp(past,now-.13,now+.13),k);
    }
  }
  vec4 projected=projectionMatrix*viewMatrix*vec4(world,1.);
  gl_FragDepth=clamp(.5+.5*projected.z/max(.0001,projected.w),0.,1.);
  gl_FragColor=now;
}`
function target(w=1,h=1){
  return new T.WebGLRenderTarget(w,h,{depthTexture:new T.DepthTexture(w,h,T.UnsignedIntType)})
}
export class CloudPass{
  constructor(scene,volume){
    this.front=target();this.back=target()
    this.scene=new T.Scene()
    this.oldColour=new T.Color()
    const obj=volume.obj
    const shader=new T.ShaderMaterial({vertexShader:obj.material.vertexShader,fragmentShader:obj.material.fragmentShader,side:T.DoubleSide,transparent:true})
    shader.uniforms=obj.material.uniforms
    shader.defines={CLOUD_BUFFER:1}
    shader.depthWrite=true
    shader.forceSinglePass=true
    this.cloud=new T.Mesh(obj.geometry,shader)
    this.cloud.frustumCulled=false
    this.scene.add(this.cloud)
    const u=this.u={colour:{value:null},prior:{value:null},rangeMap:{value:null},priorRange:{value:null},
      invProjection:{value:new T.Matrix4()},prevVP:{value:new T.Matrix4()},prevEye:{value:new T.Vector3()},
      history:{value:0},drift:{value:0}}
    const mat=new T.ShaderMaterial({vertexShader:vertex,fragmentShader:'uniform mat4 projectionMatrix;\n'+fragment,
      uniforms:u,transparent:true,premultipliedAlpha:true,depthWrite:false})
    this.quad=new T.Mesh(new T.PlaneGeometry(2,2),mat)
    this.quad.visible=false;this.quad.renderOrder=5;this.quad.frustumCulled=false
    scene.add(this.quad)
    this.rotation=new T.Quaternion()
    this.previous=new T.Matrix4()
    this.eye=new T.Vector3()
    this.reset()
  }
  reset(){this.valid=false;this.quad.visible=false;this.phase=0}
  draw(renderer,camera,volume,time,weather,sky){
    const obj=volume.obj
    if(!obj.visible||!obj.geometry.instanceCount){this.reset();return}
    const w=Math.ceil(renderer.domElement.width/2),h=Math.ceil(renderer.domElement.height/2)
    // Keep the two depth attachments in sync even across quality switches.
    if(this.front.width!==w||this.front.height!==h){
      this.front.dispose();this.back.dispose()
      this.front=target(w,h);this.back=target(w,h)
      this.valid=false
    }
    const a=this.front,b=this.back,u=this.u,dt=time-this.time
    const reuse=this.valid&&dt>=0&&dt<.12&&this.sky===sky&&this.weather===weather&&
      b.width===w&&b.height===h&&this.eye.distanceToSquared(camera.position)<6400&&
      Math.abs(this.rotation.dot(camera.quaternion))>.992
    const old=renderer.getRenderTarget(),alpha=renderer.getClearAlpha()
    renderer.getClearColor(this.oldColour)
    obj.visible=false
    const jitter=obj.material.uniforms.uCloudJitter
    if(dt>0)this.phase=1-this.phase
    jitter.value=this.phase*.5
    try{
      renderer.setRenderTarget(a)
      renderer.setClearColor(0,0)
      renderer.render(this.scene,camera)
    }finally{
      renderer.setRenderTarget(old)
      renderer.setClearColor(this.oldColour,alpha)
      jitter.value=0
    }
    u.invProjection.value.copy(camera.projectionMatrixInverse)
    u.prevVP.value.copy(this.previous);u.prevEye.value.copy(this.eye)
    u.history.value=reuse?.42:0;u.drift.value=reuse?dt*2.8:0
    u.colour.value=a.texture;u.rangeMap.value=a.depthTexture
    const previous=reuse?b:a
    u.prior.value=previous.texture;u.priorRange.value=previous.depthTexture
    this.previous.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse)
    this.eye.copy(camera.position);this.rotation.copy(camera.quaternion)
    this.time=time;this.sky=sky;this.weather=weather;this.valid=true
    this.front=b;this.back=a;this.quad.visible=true
  }
}
