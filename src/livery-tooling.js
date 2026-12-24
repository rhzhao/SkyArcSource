import * as T from 'three'

// Colours are in the same display space as the original SA-07 shader.
export const titanium=[.326,.374,.419,2],bright=[.626,.676,.743,2]
export const graphite=[.099,.126,.158,2],oxide=[.311,.229,.162,2]
export const inset=[.041,.055,.073,2],rubber=[.037,.043,.054,7]
export const paint=[.991,.36,.048,4],tau=Math.PI*2
export const up=new T.Vector3(0,0,1)
export const place=(p,n,r)=>new T.Matrix4().compose(p,new T.Quaternion().setFromUnitVectors(up,n),new T.Vector3(r,r,r))

// Generate a single master for each repeated part. Each profile is a list of
// radii, axial offsets, material and (optionally) six-lobe drive depth.
export class Tooling{
  pos=[];col=[];ix=[]
  surface(n,m,colour,point){
    const start=this.pos.length/3
    for(let j=0;j<=m;j++){
      for(let i=0;i<=n;i++){
        const v=point(i/n,j/m,i,j)
        this.pos.push(v[0],v[1],v[2])
        this.col.push(...(v[3]||colour))
        if(i&&j){
          const k=start+i+(n+1)*j
          this.ix.push(k-n-2,k-n-1,k,k-n-2,k,k-1)
        }
      }
    }
  }
  turn(profile,segments,transform=(x,y,z)=>[x,y,z]){
    this.surface(segments,profile.length-1,null,(u,v,i,j)=>{
      const [radius,z,colour,flute=0]=profile[j]
      const a=tau*u,r=radius*(1.-flute*Math.cos(6*a))
      const xyz=transform(r*Math.cos(a),r*Math.sin(a),z)
      return [xyz[0],xyz[1],xyz[2],colour]
    })
  }
  torus(col,major,minor,n,m,transform){
    const row=[]
    for(let j=0;j<=m;j++){
      const a=tau*j/m
      row.push([major+minor*Math.cos(a),minor*Math.sin(a),col])
    }
    this.turn(row,n,transform)
  }
  finish(){
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(this.pos,3))
    g.setAttribute('paint',new T.Float32BufferAttribute(this.col,4))
    g.setIndex(this.ix)
    g.computeVertexNormals()
    return g
  }
}

// The inner drive has a raised rim, rolled bevel, dished face, recessed
// socket and a graphite bottom. A gap between head and washer reads in sun.
export function fastener(fine){
  const g=new Tooling()
  const profile=fine?[
    [1,-.051,inset],[1,.037,graphite],[.986,.072,graphite],[.958,.088,titanium],
    [.929,.096,bright],[.828,.094,titanium],[.802,.081,graphite],[.79,.047,inset],
    [.744,.057,inset],[.733,.113,titanium],[.716,.156,titanium],[.689,.179,bright],
    [.649,.194,bright],[.613,.198,titanium],[.476,.197,titanium],[.372,.187,titanium,.04],
    [.321,.179,bright,.085],[.288,.153,graphite,.14],[.279,.102,inset,.15],
    [.266,.078,inset,.15],[.242,.072,inset,.148],[.012,.072,inset]
  ]:[[1,.015,graphite],[.72,.133,titanium],[.26,.154,bright],[.024,.065,inset]]
  g.turn(profile,fine?24:8)
  return g.finish()
}

export function instances(name,geometry,material,matrices){
  const mesh=new T.InstancedMesh(geometry,material,matrices.length)
  mesh.name=name
  matrices.forEach((m,i)=>mesh.setMatrixAt(i,m))
  mesh.computeBoundingSphere()
  return mesh
}

// The hero and standard versions share placements, but use independent
// masters. No shadow-camera or low-quality pass has to draw close-up screws.
export function detailLOD(parent,material,near,mid,anchor=parent){
  const lod=new T.LOD()
  const empty=new T.Group()
  lod.name='SA-07 surface resolution'
  mid.visible=empty.visible=false
  lod.addLevel(near).addLevel(mid,20.3,.055).addLevel(empty,34,.064)
  // Three measures LOD range from the local pivot. Rescale the thresholds
  // to aircraft-centred distances so the animated wheels and body switch
  // together, preserving built-in camera zoom and transition hysteresis.
  const eye=new T.Vector3(),at=new T.Vector3()
  lod.update=function(camera){
    let ratio=1
    if(anchor!==parent){
      eye.setFromMatrixPosition(camera.matrixWorld)
      const local=eye.distanceTo(at.setFromMatrixPosition(this.matrixWorld))
      const centre=eye.distanceTo(at.setFromMatrixPosition(anchor.matrixWorld))
      ratio=Math.max(.0001,local)/Math.max(.0001,centre)
    }
    this.levels[1].distance=(material.uniforms.uLow?.value>.5?11:20.3)*ratio
    this.levels[2].distance=34*ratio
    T.LOD.prototype.update.call(this,camera)
  }
  parent.add(lod)
  return lod
}
