import {readFileSync} from 'node:fs'
import {setup} from './detail.mjs'
import {groundSource} from '../src/ground.js'
import {plan,dist} from '../src/urbanPlan.js'
import {buildRoads} from '../src/urbanRoads.js'
import {Flight,dt} from '../src/physics.js'
import {swellHeight,seaScale} from '../src/swells.js'
import {sprayPower} from '../src/seaPass.js'
const rng=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const {ground,coast,floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const {city}=setup()
const {strand:{parcels,...strand},architecture,roads,traffic}=city.userData
const graph=plan(ground,rng),skip=()=>{}
buildRoads({add:skip,fine:skip,fitting:skip,canal:skip,ribbon:skip},graph,[],[],ground,rng,[])
const streets=graph.routes.filter(r=>r.strand)
let climb=0
for(const {path} of streets)for(let i=1;i<path.length;i++){
  const a=path[i-1],b=path[i]
  climb=Math.max(climb,Math.abs(a.y-b.y)/dist(a,b))
}
let high=-Infinity,low=Infinity,energy=0
for(let i=0;i<8192;i++){
  const h=seaScale*swellHeight(i*7%1013-500,i*53%769+7939,i*.115)
  high=Math.max(high,h);low=Math.min(low,h);energy+=h*h
}
const f=new Flight(floor,15)
let min=Infinity,firstClear=null
const profile=[]
for(let i=0;i<31/dt;i++){
  f.step({})
  if(f.ended)throw Error(f.ended)
  const {x,y,z}=f.p
  min=Math.min(min,y)
  if(y>=20&&firstClear===null)firstClear=f.time
  if((i+1)%240===0)profile.push({t:Math.round(f.time),height:+y.toFixed(2),power:+sprayPower(y,Math.hypot(f.v.x,f.v.z),ground(x,z)).toFixed(3)})
}
console.log(JSON.stringify({
  coast:{pages:coast.pages,bytes:coast.bytes.length,sampleSpacingM:4},
  streetKm:streets.reduce((a,r)=>a+r.length,0)/1000,maxGrade:climb,streetCount:streets.length,
  plots:architecture.plots,additionalLots:parcels.length,combinedPlots:architecture.plots+parcels.length,
  strand,roads,traffic:traffic.moving,sea:{low,high,rms:Math.sqrt(energy/8192)},
  route:{min,firstClear,profile}
},null,2))
