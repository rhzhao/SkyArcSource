import {build} from 'esbuild'
import {measure} from '../tests/detail.mjs'
import {writeFileSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
if(!process.argv[2])throw Error('Pass a path to a 0.3.2 source tree with its dependencies installed')
mkdirSync('.build',{recursive:true})
const result=await build({stdin:{contents:`
  import * as T from 'three'
  import {Scenery} from './src/scenery.js'
  import {Lighting} from './src/lighting.js'
  globalThis.document={createElement:()=>({getContext:()=>new Proxy({},{get:()=>()=>{}})})}
  const scene=new T.Scene(),light=new Lighting()
  export default new Scenery(scene,light)
`,resolveDir:resolve(process.argv[2])},loader:{'.bin':'binary','.mesh':'binary'},write:false,target:'node22',bundle:true,format:'esm'})
writeFileSync('.build/earlier-out.mjs',result.outputFiles[0].text)
const {default:old}=await import('../.build/earlier-out.mjs')
console.log(JSON.stringify({airport:measure([old.airport,...old.ramp]),city:measure([old.city,...old.roofTiles]),tree:old.trees[0].geometry.index.count/3},null,2))
