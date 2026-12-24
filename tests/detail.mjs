import * as T from 'three'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {groundSource,waterLevel} from '../src/ground.js'
import {lakeshore} from '../src/lakeshore.js'
import {basins} from '../src/lakebeds.js'
import {Flight} from '../src/physics.js'
import {buildCity} from '../src/districts.js'
import {buildAirport} from '../src/airport.js'
import {Harbour} from '../src/harbour.js'
import {plant} from '../src/conifers.js'
import {crown,treeSpecies} from '../src/forestModels.js'
import {Maritime} from '../src/maritime.js'
import {meadowModel,meadowSpecies,grassCount} from '../src/meadowModels.js'
import {Coast} from '../src/coast.js'
import {fittings} from '../src/airframe.js'

const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const {floor,ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
// All modeled geometry, including instances beyond the camera frustum.
// Count point lights separately and do not multiply by shadow/mirror passes.
export function measure(group){
  const result={meshBatches:0,items:0,triangles:0,points:0}
  for(const obj of (Array.isArray(group)?group:[group])){
    obj.traverse(o=>{
      if(o.isPoints){result.points+=o.geometry.attributes.position.count;return}
      if(!o.isMesh)return
      const n=o.isInstancedMesh?o.count:1,g=o.geometry
      for(const attr of Object.values(g.attributes))if(!attr.array.every(Number.isFinite))throw Error('Invalid vertices')
      if(o.isInstancedMesh&&!o.instanceMatrix.array.every(Number.isFinite))throw Error('Invalid transforms')
      if(g.index&&!g.index.array.every(v=>v<g.attributes.position.count))throw Error('Bad index')
      result.meshBatches++
      result.items+=n
      result.triangles+=n*(g.index||g.attributes.position).count/3
    })
  }
  return result
}
export function setup(){
  const light={u:{uTime:{value:0}},material:(vertexShader,fragmentShader,u={},opts)=>new T.ShaderMaterial({vertexShader,fragmentShader,uniforms:u,...opts})}
  const cityScene=new T.Scene(),blocks=[]
  const {city,roofTiles,urban}=buildCity(cityScene,light,null,blocks,ground,random)
  const {airport,airportBlocks}=buildAirport(new T.Scene(),light,new T.ShaderMaterial(),ground,random)
  const port=new Harbour(new T.Scene(),light,ground,random)
  const woodland=plant(ground,random,urban)
  return {airport,airportBlocks,city,blocks,roofTiles,port,woodland,urban}
}
export function lakeRuns(){
  return basins.map((b,i)=>{
    const f=new Flight(floor,i+9)
    let min=1e5,over=0
    for(let k=0;k<3600;k++){
      f.step({})
      min=Math.min(min,f.agl)
      if(waterLevel(f.p.x,f.p.z)>ground(f.p.x,f.p.z))over++
    }
    let area=0,depth=0
    for(let z=-b.a;z<b.a;z+=16)for(let x=-b.a;x<b.a;x+=16){
      const d=waterLevel(x+b.x,z+b.z)-ground(x+b.x,z+b.z)
      if(d>0){depth=Math.max(d,depth);area+=256}
    }
    const light={u:{uTime:{value:0}},material:()=>new T.MeshBasicMaterial()}
    const shore=measure(lakeshore(b,ground,random(3517+i),light))
    return {route:i+10,shore,elevation:b.y,areaKm2:+(area*1e-6).toFixed(3),maxDepth:+depth.toFixed(1),time:f.time.toFixed(2),minimumClearance:+min.toFixed(1),secondsOverWater:+(over/120).toFixed(2),ended:f.ended}
  })
}
function marineReport(){
  const light={u:{uTime:{value:0},uSun:{value:new T.Vector3(.3,.8,.25)}},material:()=>new T.MeshBasicMaterial()}
  const scene=new T.Scene(),ocean=new Maritime(scene,light,ground,random)
  const shore=new Coast(scene,light,ground,random)
  const sites=small=>shore.tiles.filter(s=>s.small===small).reduce((sum,s)=>sum+s.count,0)
  return {windTurbines:ocean.towers.length,towerTriangles:ocean.wind.stems.geometry.index.count/3,rotorTriangles:ocean.wind.rotors.geometry.index.count/3,buoys:ocean.buoys.reduce((n,c)=>n+c.sites.length,0),
    shipRoutes:ocean.fleets.map(({mesh,routes})=>({model:mesh.name,count:routes.length,near:mesh.geometry.index.count/3,
      minDepthM:+Math.min(...routes.map(r=>{
        let d=Infinity
        for(let i=0;i<4096;i++){
          const {x,z}=r.pose(i/4096*r.period)
          d=Math.min(d,-ground(x,z))
        }
        return d
      })).toFixed(3)})),rocks:sites(false),pebbles:sites(true)}
}
function powerRuns(){
  return [1,1.1,1.2].map(throttle=>{
    const f=new Flight(floor)
    f.throttle=throttle
    for(let i=0;i<480;i++)f.step()
    return {lever:throttle,seconds:4,stage:+f.afterburn.toFixed(4),kmh:+(f.speed*3.6).toFixed(3)}
  })
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
  const {airport,airportBlocks,city,blocks,roofTiles,port,woodland,urban}=setup()
  const species=treeSpecies.map((name,i)=>({
    name,count:woodland.reduce((v,t)=>v+t.count[i],0),
    near:crown(i,true,random).index.count/3,intermediate:crown(i,'branch',random).index.count/3,medium:crown(i,false,random).index.count/3,far:4
  }))
  console.log(JSON.stringify({
    airport:measure(airport),airportBounds:airportBlocks.length,
    city:measure([city,...roofTiles]),cityBounds:blocks.length,harbour:measure(port.group),
    airportStats:airport.userData.stats,architecture:city.userData.architecture,roads:city.userData.roads,traffic:city.userData.traffic,sea:marineReport(),power:powerRuns(),
    meadow:meadowSpecies.map((name,i)=>({name,type:i<grassCount?'grass':'flower',triangles:meadowModel(i,random).index.count/3})),
    species,trees:species.reduce((sum,v)=>sum+v.count,0),urban:urban.length/4,
    airframeFittings:fittings().index.count/3,lakes:lakeRuns()
  },null,2))
}
