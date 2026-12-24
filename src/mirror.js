import * as T from 'three'
import {basins} from './lakebeds.js'

// Project skerries, trees, weather, buildings and the player into one
// mirrored view. Each lake has its own elevation. Other water surfaces
// use the terrain trace until the aircraft comes close.
export const mirrorShader=`
uniform sampler2D uMirror;
uniform mat4 uReflection;
uniform float uMirrorHeight, uMirrorAmount;
vec3 reflectScene(vec3 p,vec2 slope,vec3 fallback){
  if(abs(p.y-uMirrorHeight)>.4||uMirrorAmount<=.001)return fallback;
  vec4 pos=uReflection*vec4(p,1.);
  if(pos.w<=.2)return fallback;
  vec2 uv=.5+.5*pos.xy/pos.w;
  vec2 delta=clamp(slope,vec2(-.1),vec2(.1))*vec2(.064,.21);
  uv+=delta;
  float inside=smoothstep(.0,.035,min(min(uv.x,uv.y),min(1.-uv.x,1.-uv.y)));
  vec3 sampleColor=texture2D(uMirror,uv).rgb;
  return mix(fallback,sampleColor,inside*uMirrorAmount);
}`

export class Mirror{
  camera=new T.PerspectiveCamera()
  normal=new T.Vector3(0,1,0)
  plane=new T.Plane()
  clip=new T.Vector4()
  corner=new T.Vector4()
  look=new T.Vector3()
  constructor(light){
    this.uniforms={uMirror:{value:null},uReflection:{value:new T.Matrix4()},uMirrorHeight:{value:-1},uMirrorAmount:{value:0}}
    this.light=light
  }
  draw(renderer,scene,camera,sea,lakes,low){
    const eye=camera.position,u=this.uniforms
    u.uMirrorAmount.value=0
    if(low||!this.light.u.uTrace.value)return
    let h=0,amount=1-T.MathUtils.smoothstep(eye.y,370,710)
    for(const {x,z,y,a,b,c,s} of basins){
      const dx=eye.x-x,dz=eye.z-z
      const r=Math.hypot((dx*c-dz*s)/a,(dx*s+dz*c)/b)
      const near=(1-T.MathUtils.smoothstep(r,1.02,1.86))*(1-T.MathUtils.smoothstep(eye.y-y,1250,2080))
      if(eye.y>y+1&&near>amount){h=y;amount=near}
    }
    if(amount<.01||eye.y<=h+.3)return
    if(!this.target){
      this.target=new T.WebGLRenderTarget(1344,840,{generateMipmaps:true,minFilter:T.LinearMipmapLinearFilter})
      u.uMirror.value=this.target.texture
    }
    const cam=this.camera
    cam.position.copy(eye);cam.position.y=2*h-eye.y
    cam.up.set(0,1,0).applyQuaternion(camera.quaternion)
    cam.up.y*=-1
    camera.getWorldDirection(this.look)
    this.look.y*=-1
    cam.lookAt(this.look.add(cam.position))
    cam.updateMatrixWorld()
    cam.projectionMatrix.copy(camera.projectionMatrix)
    // Allow an overscan border for the displacement of lake wavelets.
    const e=cam.projectionMatrix.elements
    e[0]*=.88;e[5]*=.88
    // The water line replaces the normal near plane, so underwater ground
    // cannot cover the reflection of a pier or of the far shore.
    const plane=this.plane.set(this.normal,-h-.018).applyMatrix4(cam.matrixWorldInverse)
    const a=this.clip.set(plane.normal.x,plane.normal.y,plane.normal.z,plane.constant)
    const q=this.corner.set(Math.sign(a.x)/e[0],Math.sign(a.y)/e[5],-1,(1+e[10])/e[14])
    const denom=a.dot(q)
    if(denom<.001)return
    a.multiplyScalar(2/denom)
    e[2]=a.x;e[6]=a.y;e[10]=a.z+1;e[14]=a.w
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert()
    u.uReflection.value.multiplyMatrices(cam.projectionMatrix,cam.matrixWorldInverse)
    const previous=renderer.getRenderTarget()
    const visible=sea.visible
    sea.visible=false
    for(const site of lakes.sites){site.wasVisible=site.surface.visible;site.surface.visible=false}
    try{
      renderer.setRenderTarget(this.target)
      renderer.render(scene,cam)
      u.uMirrorHeight.value=h;u.uMirrorAmount.value=amount
    }finally{
      renderer.setRenderTarget(previous)
      sea.visible=visible
      for(const site of lakes.sites)site.surface.visible=site.wasVisible
    }
  }
}
