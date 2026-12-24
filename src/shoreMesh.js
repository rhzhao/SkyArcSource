import * as T from 'three'

export function coastMap(coast){
  const map=new T.DataTexture(coast.bytes,coast.size,coast.rows,T.RGFormat)
  map.magFilter=map.minFilter=T.NearestFilter
  map.needsUpdate=true
  return map
}

// Add fine triangles just in the marked cells. Keep the original skirt and
// the shared patch border. position.y encodes an explicit subcell height.
export function shorePatch(base,coast,x,z){
  const coarse=base.attributes.position,table=coast.index
  let count=0
  for(let j=0;j<64;j++)for(let i=0;i<64;i++)if(table[(j+z)*1024+x+i])count++
  if(!count)return base
  const p=new Float32Array((coarse.count+81*count)*3)
  p.set(coarse.array)
  const index=[],mesh=new T.BufferGeometry()
  let vertex=coarse.count
  function quad(a,b,c,d){index.push(a,c,b,c,d,b)}
  for(let j=0;j<64;j++)for(let i=0;i<64;i++){
    if(!table[(j+z)*1024+x+i]){
      const a=j*65+i
      quad(a,a+1,a+65,a+66)
      continue
    }
    for(let v=0;v<9;v++)for(let u=0;u<9;u++,vertex++){
      const dx=i*32+u*4-1024,dz=j*32+v*4-1024
      p[vertex*3]=dx
      p[vertex*3+1]=4096+coast.ground((x-480)*32+dx,(z-480)*32+dz)
      p[vertex*3+2]=dz
      if(u<8&&v<8)quad(vertex,vertex+1,vertex+9,vertex+10)
    }
  }
  for(const i of base.index.array.subarray(64*64*6))index.push(i)
  mesh.setAttribute('position',new T.BufferAttribute(p,3))
  mesh.setIndex(index)
  mesh.boundingSphere=base.boundingSphere
  return mesh
}

