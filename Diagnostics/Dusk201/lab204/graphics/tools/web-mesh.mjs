// Offline adapter for the original SkyArcWeb art. Never executed by the game.
import {createRequire} from 'node:module'
import {readFileSync as read,writeFileSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {runInThisContext} from 'node:vm'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const root=resolve(process.env.SKYARC_WEB || '../SkyArcWeb')
const pkg=resolve(root,'package.json'),req=createRequire(pkg)
if(JSON.parse(read(pkg)).version!=='0.7.4')throw Error('Need SkyArcWeb 0.7.4')
const src=read(root+'/src/model.js','utf8')+`
const hull=curvedSurface(convert(arc),true)
const glass=splitGlass(hull)
const parts={Airframe:hull,Trim:fittings(),Canopy:glass}
const legs=wheels(convert(gear),new T.MeshStandardMaterial())
legs.updateMatrixWorld(true)
for(const [i,leg] of legs.children.entries())for(const [j,mesh] of leg.children.entries()){
 parts['Gear_'+i+'_'+j]=mesh.geometry.clone().applyMatrix4(mesh.matrixWorld)
}
globalThis.exportParts=parts`
const bundle=await req('esbuild').build({stdin:{contents:src,resolveDir:root+'/src'},loader:{'.mesh':'binary'},target:'es2020',bundle:true,write:false,format:'iife'})
runInThisContext(bundle.outputFiles[0].text)
mkdirSync('.local/art',{recursive:true})
const parts=[]
for(const [name,g] of Object.entries(globalThis.exportParts)){
 const {position:p,normal:n,paint:c}=g.attributes
 const v=new Float32Array(p.count*10)
 for(let i=0;i<p.count;i++) {
   v.set(p.array.subarray(3*i,3*i+3),10*i)
   v.set(n.array.subarray(3*i,3*i+3),10*i+3)
   v.set(c.array.subarray(4*i,4*i+4),10*i+6)
 }
 if(!v.every(Number.isFinite))throw Error(name+' non-finite')
 const indices=Uint32Array.from(g.index.array)
 const buffer=Buffer.concat([Buffer.from(v.buffer),Buffer.from(indices.buffer)])
 writeFileSync('.local/art/'+name+'.bin',buffer)
 g.computeBoundingBox()
 const bounds=g.boundingBox
 parts.push({name,vertices:p.count,indices:indices.length})
 console.log(name,p.count,indices.length/3,[...bounds.min,...bounds.max].map(x=>x.toFixed(2)).join(','))
}
writeFileSync('.local/art/parts.json',JSON.stringify(parts,null,2))
