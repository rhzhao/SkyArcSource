// node tests/geology.mjs [path/to/0.5.0]
// Geometry only, no WebGL. Pass a prior source tree for a live baseline.
// Counts are triangles per actual object at its closest LOD and per equal
// area of relief. They do not measure draw time, pixel quality or total
// triangles in a frame, which depend on culling, level and camera pose.
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import * as T from 'three'

const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
export const cameras=[
  {id:'cove',eye:[3734,32,1194],target:[3704,13,1274]},
  {id:'tideline',eye:[3748,18,1243],target:[3714,10,1281]},
  {id:'stacks',eye:[-2448,71,3130],target:[-2341,10,3054]},
  {id:'cliff',eye:[4712,1646,-5987],target:[4762,1595,-5903]},
  {id:'snow',eye:[4814,1890,-5856],target:[4848,1866,-5804]}
]
export async function loadRocks(root=fileURLToPath(new URL('..',import.meta.url))){
  const source=file=>import(pathToFileURL(resolve(root,'src',file)))
  const {Alpine}=await source('alpine.js'),{Scree}=await source('scree.js')
  const {groundSource}=await source('ground.js')
  const {ground}=groundSource(readFileSync(resolve(root,'assets','terrain.bin')))
  const scene=new T.Scene()
  const light={material:(vs,fs,uniforms={})=>new T.ShaderMaterial({vertexShader:vs,fragmentShader:fs,uniforms})}
  const alpine=new Alpine(scene,light,ground,random),talus=new Scree(scene,light,ground,random)
  return {scene,alpine,talus,coast:alpine.coast,ground}
}
export function measureRocks({alpine,talus,coast}){
  const rock=coast.tiles.find(t=>!t.small).base
  const pebble=coast.tiles.find(t=>t.small).base
  const tile=alpine.surfaces[0]
  const width=tile.attributes.position.getX(tile.attributes.position.count-1)
  return {
    stack:{triangles:rock.fine.count/3,forms:rock.variants??1},
    pebble:{triangles:pebble.fine.count/3,forms:pebble.variants??1},
    scree:{triangles:(talus.base?.fine??talus.cells[0].mesh.geometry.index).count/3,forms:talus.base?.variants??1},
    relief128mSquare:{triangles:tile.index.count/3*(128/width)**2}
  }
}
function views({scene,alpine,talus,coast}){
  const camera=new T.PerspectiveCamera(49,5/3,.48,49000)
  return cameras.map(({id,eye,target})=>{
    camera.position.set(...eye);camera.lookAt(...target)
    camera.updateMatrixWorld()
    alpine.update(camera.position,false);talus.update(camera.position,false)
    scene.updateMatrixWorld()
    const frustum=new T.Frustum().setFromProjectionMatrix(
      new T.Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse))
    let drawCalls=0,submittedTriangles=0
    scene.traverseVisible(obj=>{
      if(!obj.isMesh||obj.frustumCulled&&!frustum.intersectsObject(obj))return
      const g=obj.geometry
      if(g.instanceCount===0)return
      drawCalls++
      submittedTriangles+=g.index.count/3*(g.instanceCount??1)
    })
    const instances=batch=>batch?.mesh.geometry.instanceCount??0
    return {id,eye,target,drawCalls,submittedTriangles,
      detailInstances:{stack:instances(coast.stacks),pebble:instances(coast.shingle),scree:instances(talus.close)},
      detailTiles:alpine.cells.filter(c=>c.mesh.visible&&c.mesh.geometry===alpine.surfaces[0]&&
        frustum.intersectsObject(c.mesh)).length}
  })
}
// Closest geometry before v0.6. The 256 m tile in v0.5 used a 4 m grid.
export const baseline={
  stack:{triangles:103,forms:1},pebble:{triangles:33,forms:1},scree:{triangles:86,forms:1},
  relief128mSquare:{triangles:2048}
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
  const previous=process.argv[2]?await loadRocks(process.argv[2]):null
  const current=await loadRocks()
  const before=previous?measureRocks(previous):baseline,after=measureRocks(current)
  const ratios=Object.fromEntries(Object.keys(before).map(k=>
    [k,Number((after[k].triangles/before[k].triangles).toFixed(3))]))
  console.log(JSON.stringify({before,after,ratios,
    previousViews:previous?views(previous):undefined,currentViews:views(current)},null,2))
}
