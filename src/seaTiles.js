import * as T from 'three'

// Keep every original triangle, including the stretched horizon ring.
// Only the index buffers are partitioned. Shared positions stay on the
// same 4 m lattice as oceanVertex even when crossing negative coordinates.
export class SeaTiles {
  constructor(grid,material){
    this.group=new T.Group()
    this.frustum=new T.Frustum()
    this.matrix=new T.Matrix4()
    this.box=new T.Box3()
    this.offset=new T.Vector3()
    const pos=grid.attributes.position,source=grid.index.array
    const n=Math.sqrt(pos.count)-1
    const edges=[0,1,128,256,384,n-1,n]
    for(let j=1;j<edges.length;j++)for(let i=1;i<edges.length;i++){
      const x=edges[i-1],z=edges[j-1],w=edges[i]-x,h=edges[j]-z
      const indices=new Uint32Array(w*h*6)
      for(let row=0;row<h;row++){
        const from=((z+row)*n+x)*6
        indices.set(source.subarray(from,from+w*6),row*w*6)
      }
      const g=new T.BufferGeometry()
      g.setAttribute('position',pos)
      g.setIndex(new T.BufferAttribute(indices,1))
      const tile=new T.Mesh(g,material)
      const start=z*(n+1)+x,end=(z+h)*(n+1)+x+w
      const box=new T.Box3(new T.Vector3(pos.getX(start),-32,pos.getZ(start)),
        new T.Vector3(pos.getX(end),32,pos.getZ(end)))
      g.boundingBox=box
      g.boundingSphere=box.getBoundingSphere(new T.Sphere())
      tile.renderOrder=2
      tile.frustumCulled=false
      tile.matrixAutoUpdate=false
      this.group.add(tile)
    }
  }
  update(camera){
    this.frustum.setFromProjectionMatrix(this.matrix.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse))
    const {x,z}=camera.position
    this.offset.set(4*Math.floor(x/4),0,4*Math.floor(z/4))
    for(const tile of this.group.children){
      this.box.copy(tile.geometry.boundingBox).translate(this.offset)
      tile.visible=this.frustum.intersectsBox(this.box)
    }
  }
}
