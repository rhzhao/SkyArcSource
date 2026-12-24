import * as T from 'three'
import {Kit,tau} from './apronKit.js'

// Build a painted component once. A wheel, a lighting assembly, a truss
// bay or even a whole vehicle then costs a transform at each location.
const vertex=`
attribute vec3 paint;
varying vec3 vP,vN,vC,vSize;
void main(){
 mat4 m=modelMatrix*instanceMatrix;
 vP=(m*vec4(position,1.)).xyz;
 mat3 basis=mat3(m);
 vec3 sq=vec3(dot(basis[0],basis[0]),dot(basis[1],basis[1]),dot(basis[2],basis[2]));
 vN=normalize(basis*(normal/sq));
 vC=paint*instanceColor;
 vSize=sqrt(sq);
 gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}
`
const cube=new T.BoxGeometry()
export const sides=[-1,1]
export class Component extends Kit{
  // Cylindrical raking members and pipework. Omit internal end faces where
  // struts abut their end plates. This also makes the seam normals radial.
  pipe(a,b,r,c,n=8){
    const d=new T.Vector3().fromArray(b).sub(new T.Vector3().fromArray(a))
    const h=d.length()
    if(h<1e-6)throw Error('Empty structural member')
    const q=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),d.normalize())
    const start=this.xyz.length/3,v=new T.Vector3()
    for(let i=0;i<n;i++){
      const t=tau*i/n
      v.set(r*Math.sin(t),0,r*Math.cos(t)).applyQuaternion(q)
      for(const p of [a,b])this.point([p[0]+v.x,p[1]+v.y,p[2]+v.z],c)
      const lo=start+2*i,hi=start+2*((i+1)%n)
      this.index.push(lo,hi,lo+1,hi,hi+1,lo+1)
    }
  }
  // Stroke a tubular hoop around the local axis (guard rings, hoses,
  // wheel flanges). Centreline and pipe section have independent radii.
  hoop(axis,x,y,z,r,t,c,n=18,k=6){
    const start=this.xyz.length/3
    for(let i=0;i<n;i++)for(let j=0;j<k;j++){
      const h=t*Math.sin(j*tau/k),d=r+t*Math.cos(j*tau/k)
      const u=d*Math.cos(i*tau/n),v=d*Math.sin(i*tau/n)
      this.point(axis==='x'?[x+h,y+u,z+v]:axis==='z'?[x+u,y+v,z+h]:[x+v,y+h,z+u],c)
      const a=start+i*k,b=start+((i+1)%n)*k,next=(j+1)%k
      this.index.push(a+j,b+j,a+next,b+j,b+next,a+next)
    }
  }
  geometry(){
    const pos=cube.attributes.position,ind=cube.index,helper=new T.Object3D(),p=new T.Vector3()
    for(const [x,y,z,w,h,d,c,ry,rz] of this.blocks.parts){
      helper.scale.set(w,h,d);helper.position.set(x,y,z);helper.rotation.set(0,ry,rz)
      helper.updateMatrix()
      const start=this.xyz.length/3
      for(let j=0;j<pos.count;j++)this.point(p.fromBufferAttribute(pos,j).applyMatrix4(helper.matrix).toArray(),c)
      for(let j=0;j<ind.count;j++)this.index.push(start+ind.getX(j))
    }
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(this.xyz,3))
    g.setAttribute('paint',new T.Float32BufferAttribute(this.colors,3))
    g.setIndex(this.index);g.computeVertexNormals();g.computeBoundingSphere()
    return g
  }
}
const neutral=[1,1,1]
// Keep the aircraft silhouettes in the static sun pass. Its orthographic
// camera is deliberately far from the field and is not a player's eye.
class FlightLine extends T.LOD{
  update(camera){
    if(camera.layers.isEnabled(3)){
      this.levels[0].object.visible=true
      return
    }
    super.update(camera)
  }
}
export class Modules{
  constructor(){
    this.models=new Map()
    this.tiles=new Map()
    this.inventory={aircraft:{},groundSupport:{}}
    this.list=[]
  }
  record(category,name,x,z){
    const counts=this.inventory[category]
    counts[name]=(counts[name]||0)+1
    this.list.push({category,name,x,z})
  }
  define(name,build){
    if(this.models.has(name))throw Error('Duplicate airport component '+name)
    const kit=new Component()
    build(kit)
    this.models.set(name,kit.geometry())
  }
  // Cull fittings independently of their parent structures. The groups'
  // opposite translations preserve world-space transforms while placing
  // each LOD origin at the centre of its own 160-metre strip.
  place(name,x,y,z,range=245,yaw=0,scale=1,color=neutral,roll=0){
    const cx=x<1100?1005:x<1220?1160:1320,cz=Math.floor(z/160)*160+80
    const key=[cx,cz,range].join('/')
    let tile=this.tiles.get(key)
    if(!tile)this.tiles.set(key,tile={cx,cz,range,models:new Map()})
    if(!tile.models.has(name))tile.models.set(name,[])
    tile.models.get(name).push({x,y,z,yaw,scale,color,roll})
  }
  draw(airport,mat){
    const material=new T.ShaderMaterial({uniforms:mat.uniforms,vertexShader:vertex,fragmentShader:mat.fragmentShader,side:T.DoubleSide})
    const groups=[],stats={},helper=new T.Object3D(),rgb=new T.Color()
    for(const {cx,cz,range,models} of this.tiles.values()){
      const aircraftTile=Array.from(models.keys()).some(name=>name in this.inventory.aircraft)
      const lod=aircraftTile?new FlightLine():new T.LOD(),near=new T.Group()
      if(aircraftTile)lod.layers.enable(3)
      lod.position.set(cx,40,cz);near.position.set(-cx,-40,-cz)
      lod.name='Airfield '+cx+' / '+cz
      lod.addLevel(near,0);lod.addLevel(new T.Group(),range,.08)
      for(const [name,parts] of models){
        const shape=this.models.get(name)
        if(!shape)throw Error('Unknown airport component '+name)
        const mesh=new T.InstancedMesh(shape,material,parts.length)
        mesh.name=name
        if(aircraftTile)mesh.layers.enable(3)
        for(const [i,{x,y,z,yaw,scale,color,roll}] of parts.entries()){
          helper.position.set(x,y,z);helper.rotation.set(0,yaw,roll)
          if(Array.isArray(scale))helper.scale.fromArray(scale)
          else helper.scale.setScalar(scale)
          helper.updateMatrix()
          mesh.setMatrixAt(i,helper.matrix);mesh.setColorAt(i,rgb.setRGB(...color))
        }
        mesh.matrixAutoUpdate=false;mesh.computeBoundingSphere()
        near.add(mesh)
        const e=stats[name]??={instances:0,triangles:0}
        e.instances+=mesh.count;e.triangles+=mesh.count*shape.index.count/3
      }
      groups.push(lod);airport.add(lod)
    }
    const counts={}
    for(const [category,types] of Object.entries(this.inventory)){
      counts[category]={count:Object.values(types).reduce((s,n)=>s+n,0),models:Object.keys(types).length,types}
    }
    let triangles=0,meshBatches=0
    airport.traverse(o=>{
      if(!o.isMesh)return
      triangles+=(o.geometry.index||o.geometry.attributes.position).count/3*(o.isInstancedMesh?o.count:1)
      meshBatches++
    })
    Object.assign(airport.userData,{stats:{...counts,triangles,meshBatches,detailTiles:groups.length,components:stats},inventory:this.list})
    return groups.filter(group=>!group.layers.isEnabled(3))
  }
}
