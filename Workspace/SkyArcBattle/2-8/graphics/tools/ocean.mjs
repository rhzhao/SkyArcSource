// Convert our own Web meshes. Export a separate JS wave test fixture in metres.
import {createRequire} from 'node:module'
import {readFileSync as read,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {runInThisContext} from 'node:vm'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const root=resolve(process.env.SKYARC_WEB || '../SkyArcWeb')
const pkg=resolve(root,'package.json'),req=createRequire(pkg)
if(JSON.parse(read(pkg)).version!=='0.7.4')throw Error('Need SkyArcWeb 0.7.4')
const src=read(root+'/src/offshoreWind.js','utf8')+`
import {navigationMark} from './offshoreMarks.js'
import {yacht,freighter,ferry} from './offshoreVessels.js'
globalThis.kit=[turbine(),rotor(),navigationMark(0,false),navigationMark(1,false),yacht(false),freighter(false),ferry(false)]
`
const bundle=await req('esbuild').build({stdin:{contents:src,resolveDir:root+'/src'},target:'es2020',bundle:true,write:false,format:'iife'})
runInThisContext(bundle.outputFiles[0].text)
let chunks=[]
for(const g of globalThis.kit){
 const {position:p,normal:n,paint:c}=g.attributes
 const v=new Float32Array(p.count*11)
 for(let i=0;i<p.count;i++){
   v.set(p.array.subarray(3*i,3*i+3),11*i)
   v.set(n.array.subarray(3*i,3*i+3),11*i+3)
   v.set(c.array.subarray(4*i,4*i+4),11*i+6)
 }
 const indices=Uint32Array.from(g.index.array)
 if(!v.every(Number.isFinite)||indices.length%3)throw Error('bad mesh')
 chunks.push(Buffer.from(Uint32Array.of(p.count,indices.length).buffer),Buffer.from(v.buffer),Buffer.from(indices.buffer))
 console.log(p.count,indices.length/3)
}
writeFileSync('graphics/assets/harbour.mesh',Buffer.concat(chunks))
const {swellHeight,seaScale}=await import(pathToFileURL(root+'/src/swells.js'))
const probes=new Float32Array(4096*8)
const web=read('fixtures/web/00-skimming.bin')
for(let i=0;i<4096;i++){
 const j=i%3600
 const x=web.readDoubleLE(28+j*772)+(i>=3600?(i-3800)*42:0)
 const z=web.readDoubleLE(44+j*772)
 const at=8*i
 probes.set([x,z,(j+1)/120,0],at)
 const slope={}
 const h=seaScale*swellHeight(probes[at],probes[at+1],probes[at+2],slope)
 probes.set([h,slope.x*seaScale,slope.z*seaScale,0],at+4)
}
writeFileSync('graphics/assets/web-waves.f32',Buffer.from(probes.buffer))
