import * as T from 'three'
// A tightly fitted sun camera keeps panel shadows crisp without a world-sized map.
export class AircraftShadow {
  camera=new T.OrthographicCamera(-13,13,13,-13,1,56)
  depth=new T.MeshDepthMaterial({side:T.DoubleSide})
  target=new T.WebGLRenderTarget(1280,1280,{
    minFilter:T.NearestFilter,magFilter:T.NearestFilter,generateMipmaps:false,
    depthTexture:new T.DepthTexture(1280,1280,T.UnsignedIntType)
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

// Three static solar maps. Keep their projections tight and independent.
// Only bake a map on the first visit and on changes of sun position.
class SiteShadow{
  last=-1
  constructor(light,name,layer,center,radius,size){
    this.center=center
    this.camera=new T.OrthographicCamera(-radius,radius,radius,-radius,10,radius*3.6+500)
    this.camera.layers.set(layer)
    this.target=new T.WebGLRenderTarget(size,size,{
      format:T.RedFormat,minFilter:T.NearestFilter,magFilter:T.NearestFilter,generateMipmaps:false,
      depthTexture:new T.DepthTexture(size,size,T.UnsignedIntType)
    })
    this.light=light
    this.matrix=light.u['u'+name+'Matrix'].value
    light.u['u'+name+'Depth'].value=this.target.depthTexture
    this.distance=radius*1.68
  }
  bake(renderer,scene,depth){
    if(this.light.index===this.last)return
    const c=this.camera
    c.position.copy(this.center).addScaledVector(this.light.u.uSun.value,this.distance)
    c.lookAt(this.center)
    c.updateMatrixWorld()
    this.matrix.multiplyMatrices(c.projectionMatrix,c.matrixWorldInverse)
    const old=scene.overrideMaterial,screen=renderer.getRenderTarget()
    scene.overrideMaterial=depth
    renderer.setRenderTarget(this.target)
    renderer.render(scene,c)
    renderer.setRenderTarget(screen)
    scene.overrideMaterial=old
    this.last=this.light.index
  }
}
export class CityShadow{
  depth=new T.MeshDepthMaterial({side:T.DoubleSide})
  constructor(scenery,light){
    this.scenery=scenery
    this.urban=new SiteShadow(light,'City',2,new T.Vector3(2530,103,-3000),2410,2560)
    this.bay=new SiteShadow(light,'Bay',2,new T.Vector3(2470,72,2050),2820,2048)
    this.airport=new SiteShadow(light,'Airport',3,new T.Vector3(1310,45,6140),1360,2048)
  }
  update(renderer,scene){
    if(this.scenery.city.visible)this.urban.bake(renderer,scene,this.depth)
    if(this.scenery.city.visible)this.bay.bake(renderer,scene,this.depth)
    if(this.scenery.airport.visible)this.airport.bake(renderer,scene,this.depth)
  }
}
