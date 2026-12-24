import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto'
import {gzipSync} from 'node:zlib';
const engine=fileURLToPath(new URL('../../',import.meta.url));
const web=resolve(process.env.SKYARC_WEB || join(engine,'../SkyArcWeb'));
const assets=join(engine,'graphics/assets');
const lib=file=>import(pathToFileURL(join(web,file)));
const T=await lib('node_modules/three/build/three.module.js');
const {groundSource}=await lib('src/ground.js');
const {buildCity}=await lib('src/districts.js');
const {ground}=groundSource(readFileSync(join(web,'assets/terrain.bin')));
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296};
const light={u:{uTime:{value:0}},material:(vertexShader,fragmentShader,u={},opts)=>new T.ShaderMaterial({vertexShader,fragmentShader,uniforms:u,...opts})};
const blocks=[];
const {city,roofTiles,urban}=buildCity(new T.Scene(),light,null,blocks,ground,random);
const {plan}=await lib('src/urbanPlan.js')
let {routes,river}=plan(ground,random)
import assert from 'node:assert/strict'
const home=join(engine,'tools/atlas'), draft=join(engine,'.local/atlas')
const json=file=>JSON.parse(readFileSync(file,'utf8'))
const check=json(join(assets,'district.json'))
assert.equal(city.userData.architecture.plots,check.plots)
assert.equal(blocks.length,check.blocks)
assert.equal(routes.length,check.links)
assert.equal(city.userData.roads.length,check.roadLengthM)
const fmt=v=>Math.round(v*10)/10
const data={
  roads:routes.map(r=>[r.name,r.rank,fmt(r.width),r.path.flatMap(p=>[fmt(p.x),fmt(p.z)])]),
  river:river.map(({x,z,nx,nz,half})=>[x+nx*half,z+nz*half,x-nx*half,z-nz*half].map(fmt)),
  // Oriented neighbourhood envelopes including podiums and setbacks.
  blocks:blocks.map(([x,z,w,d,y,b,c=1,s=0])=>[fmt(x),fmt(z),fmt(w*2),fmt(d*2),Math.round(-Math.atan2(s,c)*1e4)/1e4,fmt(y-ground(x,z))]),
  trees:Array.from({length:urban.length/4},(_,i)=>[fmt(urban[i*4]),fmt(urban[i*4+2])]),
  anchors:city.userData.architecture.landmarks,
  places:city.userData.venues.places.map(p=>[p.id,fmt(p.x),fmt(p.z)])
}
for(const line of readFileSync(join(draft,'native.txt'),'utf8').trim().split('\n')){
 const [kind,...fields]=line.split(' ')
 const row=fields.map(Number)
 assert(row.every(Number.isFinite))
 ;(data[kind]??=[]).push(kind==='face'?row.map(fmt):row)
}
for(const [name,count] of Object.entries({boat:18,hut:7,cable:10,field:2}))assert.equal(data[name].length,count)
for(const kind of ['house','street','pier'])assert(!data[kind], 'Retired village in survey')
data.blocks.push(...data.hut)
assert(!JSON.stringify(data).includes('null'))
const field=readFileSync(join(draft,'field.bin'))
assert.equal(field.length,3073*3073*4)
let high=-1,peak=0,stems=0
for(let i=0;i<field.length;i+=4){
  const h=field.readUInt16LE(i)/8-512
  if(h>high){peak=i/4;high=h}
  stems+=field[i+3]
}
data.peak=[peak%3073*16-24576,Math.floor(peak/3073)*16-24576,high]
data.base=createHash("sha256").update(field).digest("hex")
const preset=json(join(engine,'fixtures/world/atlas-plan.json'))
assert.equal(preset.base,data.base,'The active editor preset needs the matching terrain survey')
assert.equal(preset.heights.length,0,'Bake approved elevations into the new base before publishing')
data.preset={name:preset.name,zones:preset.zones}
const riverBed=readFileSync(join(engine,'fixtures/world/eastern-river.bin'))
const levels=Buffer.alloc(riverBed.length/2)
for(let i=0;i<levels.length;i+=2)levels.writeUInt16LE(riverBed.readUInt16LE(i*2+2),i)
data.stages=levels.toString('base64')
data.quay=json(join(assets,'quay.json'))
data.cityRoadM=check.roadLengthM
data.lanes=readFileSync(join(engine,'fixtures/world/peninsula.txt'),'utf8')
data.districtMask=readFileSync(join(assets,'district.mask')).toString('base64')
writeFileSync(join(draft,"survey.json"),JSON.stringify(data))
console.log('Survey',data.peak,stems,data.roads.length,data.blocks.length,data.face.length,data.places.slice(0,6))
const zip=x=>gzipSync(x,{level:8}).toString('base64')
writeFileSync(join(draft,'payload.txt'),JSON.stringify([zip(field),zip(JSON.stringify(data)),zip(readFileSync(join(draft,'coast.bin')))]))
writeFileSync(join(draft,'places.json'),JSON.stringify(data.places))

