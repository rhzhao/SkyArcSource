import {test} from 'node:test'
import assert from 'node:assert/strict'
import {setup,measure} from './detail.mjs'
import {parcel,surveyPoint,westernAccess,belt} from '../src/urbanPlan.js'
import {promenadePose} from '../src/urbanTraffic.js'
import {groundSource} from '../src/ground.js'
import {readFileSync} from 'node:fs'

const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const {city,roofTiles,blocks}=setup()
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
  const gateway=parcel(2314,-2820,118,116)
  assert.ok(Math.hypot(gateway.X-2314,gateway.Z+2820)<1e-6)
  const hit=y=>blocks.some(([x,z,w,d,h,base=0,c=1,s=0])=>{
    const dx=2314-x,dz=-2820-z
    return y>=base-3&&y<h+3&&Math.abs(dx*c-dz*s)<w+4&&Math.abs(dx*s+dz*c)<d+4
  })
  assert.deepEqual([95,131,200,212].map(hit),[false,true,false,true])
  for(const [u,v] of [[1954,-2610],[2242,-2470],[3106,-3730]]){
    const {x,z}=surveyPoint(u,v)
    assert.ok(roadSegments.some(([a,b])=>Math.hypot(x-a,z-b)<.01))
  }
})
test('The belt, west ramps and promenade lanes remain grounded',()=>{
  for(let j=0;j<960;j++){
    const a=2*Math.PI*j/960
    for(const off of [-9,9]){
      const p=belt(a,off)
      assert.ok(ground(p.x,p.z)<22.316)
    }
  }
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
