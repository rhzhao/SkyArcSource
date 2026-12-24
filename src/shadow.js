import * as T from 'three'
// A tightly fitted sun camera keeps panel shadows crisp without a world-sized map.
export class AircraftShadow {
  camera=new T.OrthographicCamera(-13,13,13,-13,1,56)
  depth=new T.MeshDepthMaterial({side:T.DoubleSide})
  target=new T.WebGLRenderTarget(768,768,{
    minFilter:T.NearestFilter,magFilter:T.NearestFilter,generateMipmaps:false,
    depthTexture:new T.DepthTexture(768,768,T.UnsignedIntType)
  })
  constructor(plane,lighting){
    plane.model.layers.enable(1)
    plane.gear.layers.enable(1)
    this.camera.layers.set(1)
    this.u=lighting.u
    this.u.uOcclusion.value=this.target.depthTexture
  }
  update(renderer,scene,enabled){
    const c=this.camera,u=this.u
    u.uShadowOn.value=enabled?1:0
    if(!enabled)return
    c.position.copy(u.uPlane.value).addScaledVector(u.uSun.value,26)
    c.lookAt(u.uPlane.value)
    c.updateMatrixWorld()
    u.uLightMatrix.value.multiplyMatrices(c.projectionMatrix,c.matrixWorldInverse)
    scene.overrideMaterial=this.depth
    renderer.setRenderTarget(this.target)
    renderer.render(scene,c)
    renderer.setRenderTarget(null)
    scene.overrideMaterial=null
  }
}
// Static city geometry only changes its shadow when a new sun position is selected.
export class CityShadow{
  camera=new T.OrthographicCamera(-2400,2400,2400,-2400,100,7100)
  depth=new T.MeshDepthMaterial({side:T.DoubleSide})
  target=new T.WebGLRenderTarget(1536,1536,{
    minFilter:T.NearestFilter,magFilter:T.NearestFilter,generateMipmaps:false,
    depthTexture:new T.DepthTexture(1536,1536,T.UnsignedIntType)
  })
  last=-1
  constructor(scenery,light){
    this.camera.layers.set(2)
    scenery.city.layers.enable(2);this.light=light
    light.u.uCityDepth.value=this.target.depthTexture
  }
  update(renderer,scene){
    if(this.light.index===this.last)return
    this.last=this.light.index
    const c=this.camera,u=this.light.u,center=new T.Vector3(2530,20,-3000)
    c.position.copy(center).addScaledVector(u.uSun.value,3700)
    c.lookAt(center);c.updateMatrixWorld()
    u.uCityMatrix.value.multiplyMatrices(c.projectionMatrix,c.matrixWorldInverse)
    scene.overrideMaterial=this.depth
    renderer.setRenderTarget(this.target)
    renderer.render(scene,c)
    renderer.setRenderTarget(null);scene.overrideMaterial=null
  }
}
