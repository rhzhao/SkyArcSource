import * as T from 'three'

// Shared unit meshes. Keep authored parts in instance buffers, not one Object3D
// or 36 duplicated vertices per architectural feature.
const cube=new T.BoxGeometry()
const tmp=new T.Object3D(),rgb=new T.Color()
export class Batch{
  parts=[]
  box(x,y,z,w,h,d,c,ry=0,rz=0){
    this.parts.push([x,y,z,w,h,d,c,ry,rz])
  }
  draw(scene,material,shape=cube){
    const mesh=new T.InstancedMesh(shape,material,this.parts.length)
    this.parts.forEach(([x,y,z,w,h,d,c,ry,rz],i)=>{
      tmp.position.set(x,y,z);tmp.scale.set(w,h,d);tmp.rotation.set(0,ry,rz)
      tmp.updateMatrix()
      mesh.setMatrixAt(i,tmp.matrix);mesh.setColorAt(i,rgb.setRGB(...c))
    })
    mesh.computeBoundingSphere()
    mesh.matrixAutoUpdate=false;scene.add(mesh)
    this.parts.length=0
    return mesh
  }
}

