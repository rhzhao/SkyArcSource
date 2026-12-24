// Use the same model constructors for both versions. Texture painting is
// suppressed, since the geometry does not depend on the painted pixels.
import {build} from 'esbuild'
import {resolve} from 'node:path'
import {readFileSync, mkdirSync, mkdtempSync, unlinkSync, rmdirSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const source=`
  import * as T from 'three'
  import {Plane} from './src/model.js'
  import {Lighting} from './src/lighting.js'
  import {Cockpit} from './src/cockpit.js'
  const ctx=new Proxy({},{get:()=>()=>ctx})
  globalThis.document={createElement:()=>({getContext:()=>ctx})}
  const scene=new T.Scene(),light=new Lighting()
  const plane=new Plane(scene,light),cabin=new Cockpit()
  delete globalThis.document
  function triangles(root) {
    let n=0
    root.traverseVisible(obj=>{
      if(!obj.isMesh)return
      const g=obj.geometry
      if(!Object.values(g.attributes).every(a=>a.array.every(Number.isFinite)))throw Error('non-finite geometry')
      if(g.index&&!g.index.array.every(v=>v<g.attributes.position.count))throw Error('index out of range')
      if(obj.isInstancedMesh&&!obj.instanceMatrix.array.every(Number.isFinite))throw Error('non-finite placement')
      n+=(g.index||g.attributes.position).count/3*(obj.isInstancedMesh?obj.count:1)
    })
    return n
  }
  for(const g of plane.glows)g.visible=false
  plane.vectors.visible=false
  plane.gear.visible=false
  const stowed=triangles(plane.root)
  plane.gear.visible=true
  const deployed=triangles(plane.root)
  cabin.lower.visible=false
  const cockpit=triangles(cabin.scene)
  cabin.lower.visible=true
  const expanded=triangles(cabin.scene)
  export default {stowed,deployed,cockpit,expanded}
`
mkdirSync('.build',{recursive:true})
const dir=mkdtempSync(resolve('.build/models-'))
async function measure(root,id){
  const file=resolve(dir,id+'.mjs')
  await build({stdin:{contents:source,resolveDir:root},loader:{'.bin':'binary','.mesh':'binary'},
    bundle:true,target:'node22',format:'esm',platform:'node',outfile:file})
  try{return (await import(pathToFileURL(file).href)).default}
  finally{unlinkSync(file)}
}
try{
  const original=process.argv[2]?await measure(resolve(process.argv[2]),'previous'):
    Object.fromEntries(Object.entries(JSON.parse(readFileSync(
      new URL('../docs/v0.5.0/models.json',import.meta.url),'utf8'
    ))).map(([kind,entry])=>[kind,entry.after]))
  const current=await measure(process.cwd(),'current')
  const values={}
  for(const [id,before] of Object.entries(original)){
    const after=current[id]
    values[id]={before,after,ratio:+(after/before).toFixed(3)}
    if(!process.argv[2])assert.ok(after>=10*before,id)
  }
  console.log(JSON.stringify(values,null,2))
}finally{rmdirSync(dir)}
