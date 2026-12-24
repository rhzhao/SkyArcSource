import {test} from 'node:test'
import assert from 'node:assert/strict'
import {sceneNear} from '../src/precision.js'
import {pavement} from '../src/urbanPaving.js'
import {MeshBasicMaterial,Group} from 'three'
import {setup,measure} from './detail.mjs'
import {plan,closest,dist,westernAccess} from '../src/urbanPlan.js'
import {promenadePose} from '../src/urbanTraffic.js'
import {groundSource} from '../src/ground.js'
import {readFileSync} from 'node:fs'

const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const {city,roofTiles,blocks,urban}=setup()
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const network=plan(ground,random)
const {architecture,traffic,roads,roadSegments,promenade}=city.userData
test('Model families have physical instances and close-range fittings',()=>{
  assert.ok(architecture.styles.length>=12&&traffic.models.length>=8)
  assert.ok(architecture.styleCounts.every(n=>n>0)&&traffic.types.every(n=>n>0))
  assert.equal(traffic.moving+traffic.parked,traffic.types.reduce((a,b)=>a+b,0))
  assert.ok(traffic.moving+traffic.parked>=2*3966)
  assert.ok(measure([city,...roofTiles]).triangles>52224700)
  assert.ok(roofTiles.some(tile=>tile.userData.joinery))
})
test('Curved streets, arcades and the old fly-through remain in register',()=>{
  assert.ok(roads.slanted>roads.sections*.4)
  assert.ok(roads.bends>roads.links*.5)
  assert.ok(roads.exits>=12&&roads.feederLength>1500)
  assert.ok(roadSegments.every(v=>v.length===5&&v.every(Number.isFinite)))
  assert.deepEqual(architecture.landmarks.gateway,[2314,-2820])
  const hit=y=>blocks.some(([x,z,w,d,h,base=0,c=1,s=0])=>{
    const dx=2314-x,dz=-2820-z
    return y>=base-3&&y<h+3&&Math.abs(dx*c-dz*s)<w+4&&Math.abs(dx*s+dz*c)<d+4
  })
  assert.deepEqual([95,131,200,212].map(hit),[false,true,false,true])
  for(const {path} of network.routes){
    const {x,z}=path[0]
    assert.ok(roadSegments.some(([a,b])=>Math.hypot(x-a,z-b)<.01))
    assert.ok(urban.excludesVegetation(x,z,0))
  }
})
test('The river, cape, hills and villages have distinct street networks and sizes',()=>{
  const {routes,river}=network
  const groups=architecture.zones
  assert.ok(groups.centre.meanHeight>groups.suburb.meanHeight*4)
  assert.ok(groups.station.meanHeight>groups.mixed.meanHeight*1.5)
  assert.ok(groups.town.buildings>140&&groups.hills.buildings>80)
  assert.ok(routes.filter(a=>a.branch).length>45)
  assert.ok(routes.filter(a=>a.blind).length>=6)
  assert.equal(routes.filter(a=>a.bridge).length,4)
  const hill=routes.find(a=>a.hillside)
  assert.ok(hill.path.length>260&&hill.path.every(p=>p.y>ground(p.x,p.z)))
  for(const shore of routes.slice(0,2))for(const p of shore.path){
    const w=closest(river,p.x,p.z)
    assert.ok(dist(p,w)>w.half+15)
  }
  for(const p of river)assert.ok(urban.excludesVegetation(p.x,p.z))
  // The central business district cannot be regenerated over a flat sea.
  const altered=plan((x,z)=>ground(x+66,z),random).routes
  const shifted=altered.find(r=>r.hillside)
  assert.ok(Math.abs(shifted.path[0].x-hill.path[0].x)>50)
})
test('A junction submits a single pavement surface even with overlapping sidewalks',()=>{
  const g=new Group(),builder=pavement()
  for(const dir of [0,1])builder.ribbon([-30,-15,0,15,30].map(t=>({x:dir?t:0,z:dir?0:t})),12,22,25,2)
  builder.draw(g,new MeshBasicMaterial())
  const {index,attributes}=g.children[0].geometry
  let area=0
  const p=attributes.position
  for(let i=0;i<index.count;i+=3){
    const [a,b,c]=[index.getX(i),index.getX(i+1),index.getX(i+2)]
    area+=Math.abs((p.getX(b)-p.getX(a))*(p.getZ(c)-p.getZ(a))-(p.getZ(b)-p.getZ(a))*(p.getX(c)-p.getX(a)))*.5
  }
  assert.ok(Math.abs(area-(60*16*2-16**2))<.01)
  assert.ok(roads.trimmedPatches>500)
})
test('The depth range keeps the cockpit exterior clear and separates road levels at altitude',()=>{
  for(const distance of [11,14,17,33,86]){
    const near=sceneNear(650,distance)
    assert.ok(near>=.38&&near<=Math.max(.38,distance-13.8))
  }
  const near=sceneNear(2950)
  assert.ok(3000**2/(near*2**24)<.02)
  assert.equal(sceneNear(.5),.38)
})
test('Western landings and promenade lanes remain grounded',()=>{
  for(const z of [-4190,-2960,-1840]){
    const p=westernAccess(z)
    assert.ok(p.x<1800&&Math.abs(p.y-22.315)<.001)
  }
  for(let i=0;i<promenade.length-1;i++){
    const p=promenadePose(promenade,i)
    assert.ok(Math.abs(Math.hypot(p.x-promenade[i].x,p.z-promenade[i].z)-3)<1e-6)
    assert.ok(Math.abs(p.y-promenade[i].y)<1e-6)
  }
})
test('Sea bridge, ramp lanes and 25 s flight remain clear of terrain and structures',async()=>{
  const {Flight}=await import('../src/physics.js')
  const {floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
  const f=new Flight(floor,13)
  let closest=Infinity
  for(let i=0;i<3000;i++){
    f.step()
    const {x,y,z}=f.p
    closest=Math.min(closest,Math.hypot(x-632,z+2366))
    assert.equal(f.ended,'')
    for(const [bx,bz,w,d,h,bottom=-Infinity,c=1,s=0] of blocks){
      if(y>h+3||y<bottom-3)continue
      const dx=x-bx,dz=z-bz
      assert.ok(Math.abs(c*dx-s*dz)>w+4||Math.abs(s*dx+c*dz)>d+4)
    }
  }
  assert.ok(closest<12)
  for(let i=0;i<promenade.length-1;i+=.5){
    const {yaw,y}=promenadePose(promenade,i)
    const p=promenade[Math.floor(i)],q=promenade[Math.floor(i)+1]
    for(const offset of [-9,-3,0,3,9]){
      const x=p.x+(q.x-p.x)*(i%1)+offset*Math.cos(yaw)
      const z=p.z+(q.z-p.z)*(i%1)-offset*Math.sin(yaw)
      assert.ok(y>ground(x,z))
    }
  }
})
