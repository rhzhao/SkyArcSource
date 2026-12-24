// Bake exactly the fleet subset used by district.mjs. Capture the source
// routes, paint, parked/moving split and vehicle models in one deterministic pass.
import {readFileSync as read,writeFileSync as write} from 'node:fs'
import {createRequire} from 'node:module'
import {resolve} from 'node:path'
import {runInThisContext} from 'node:vm'
import {inflateSync} from 'node:zlib'
import assert from 'node:assert/strict'
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb'),esbuild=createRequire(resolve(web,'package.json'))('esbuild')
const code=await esbuild.build({stdin:{contents:"import * as T from 'three';import {groundSource} from './ground.js';import {buildCity} from './districts.js';globalThis.lib={T,groundSource,buildCity}",resolveDir:resolve(web,'src')},format:'iife',bundle:true,write:false,plugins:[{name:'routes',setup(b){
 b.onLoad({filter:/urbanTraffic\.js$/},a=>({contents:read(a.path,'utf8').replace('updateCity()\n  return updateCity','updateCity()\n  globalThis.flow={fleet,shore,meshes};return updateCity')}))
}}]})
runInThisContext(code.outputFiles[0].text)
const {T,groundSource,buildCity}=globalThis.lib
const {ground}=groundSource(read(resolve(web,'assets/terrain.bin')))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const light={u:{uTime:{value:0}},material:(v,f,u={},opts)=>new T.ShaderMaterial({vertexShader:v,fragmentShader:f,uniforms:u,...opts})}
buildCity(new T.Scene(),light,null,[],ground,random)
const {fleet,shore,meshes}=globalThis.flow
const raw=inflateSync(read('graphics/assets/district-era.bin'))
const paths=new Map(),models=[],parts=[]
const u32=(...n)=>parts.push(Buffer.from(new Uint32Array(n).buffer))
const f32=(...n)=>parts.push(Buffer.from(new Float32Array(n).buffer))
const batches=raw.readUInt32LE(12)
let offset=24+28*raw.readUInt32LE(16)+4*raw.readUInt32LE(20), moving=0, parked=0
for(let b=0;b<batches;b++){
 const n=raw.readUInt32LE(offset),m=raw.readUInt32LE(offset+4),count=raw.readUInt32LE(offset+8)
 offset+=12+12*n+4*m
 if(count&&raw[offset+51]===29){
  const k=models.length,o=meshes[k],cars=[]
  assert.equal(count,Math.ceil(fleet[k].length/6))
  for(let j=0;j<count;j++){
   const car=fleet[k][6*j],path=car.coastal?shore:car.path
   for(let c=0;c<3;c++)assert(Math.abs(raw.readFloatLE(offset+52*j+36+4*c)-o.instanceMatrix.array[96*j+12+c])<.002)
   if(!path){parked++;continue}
   assert.equal(cars.length,j)
   if(!paths.has(path))paths.set(path,paths.size)
   cars.push([paths.get(path),car.offset,car.speed??2.34,car.lane??3,...car.tint])
   moving++
  }
  models.push({b,count,cars,geo:o.geometry})
 }
 offset+=count*52
}
assert.equal(models.length,12)
u32(0x31524143,paths.size,models.length,moving)
for(const path of paths.keys()){
 u32(path.length)
 for(const p of path)f32(p.x,p.y,p.z)
}
for(const {b,count,cars,geo} of models){
 const {position,normal,finish}=geo.attributes
 u32(b,count,cars.length,position.count,geo.index.count)
 for(let i=0;i<position.count;i++)f32(...position.array.slice(i*3,i*3+3),...normal.array.slice(i*3,i*3+3),...finish.array.slice(i*4,i*4+4))
 u32(...geo.index.array)
 for(const [id,...car] of cars){u32(id);f32(...car)}
}
const stream=Buffer.concat(parts)
write('graphics/assets/traffic.bin',stream)
console.log({moving,parked,routes:paths.size,bytes:stream.length})
