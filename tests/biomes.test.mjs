import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {treeSpecies} from '../src/forestModels.js'
import {basins,waterLevel} from '../src/lakebeds.js'
import {groundSource} from '../src/ground.js'
import {Flight,routes} from '../src/physics.js'
import {lookouts} from '../src/lookouts.js'
import {setup,measure,lakeRuns} from './detail.mjs'

const {ground,floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const {airport,airportBlocks,city,blocks,roofTiles,port,woodland}=setup()
const inside=(blocks,x,y,z)=>blocks.some(([a,b,w,d,top,base=-Infinity,c=1,s=0])=>
  Math.abs((a-x)*c-(b-z)*s)<w+4&&Math.abs((a-x)*s+(b-z)*c)<d+4&&y>base-3&&y<top+3)
test('Island airport and stepped skyline have valid transforms, runway and bridge gaps stay open',()=>{
  assert.ok(measure(airport).triangles>=16576*10)
  assert.ok(measure([city,...roofTiles]).triangles>=206616*10)
  assert.ok(measure(port.group).triangles>175000)
  for(let x=1101;x<=1219;x+=2)for(let z=4570;z<7830;z+=5)assert.ok(!inside(airportBlocks,x,26,z))
  assert.ok(inside(airportBlocks,1297,91,6204))
  assert.equal(inside(blocks,2314,95,-2820),false)
  assert.equal(inside(blocks,2314,131,-2820),true)
  assert.equal(inside(blocks,2314,200,-2820),false)
  assert.equal(inside(blocks,2314,212,-2820),true)
})
test('Trees avoid water, runway and the lighthouse precinct',()=>{
  const counts=Array(treeSpecies.length).fill(0)
  assert.ok(counts.length>=8)
  for(const {list} of woodland)for(let j=0;j<list.length;j+=8){
    const x=list[j],y=list[j+1],z=list[j+2],k=list[j+4]
    counts[k]++
    assert.ok(y>waterLevel(x,z))
    assert.ok(x<1101||x>1219||z<4570||z>7830)
    assert.ok(x< -1730||x> -1030||z<3560||z>3970)
  }
  assert.ok(counts.every(n=>n>22000))
})
test('Each high lake has a dry rim, a matching water contact and clear 30 s departure',()=>{
  for(const l of basins){
    for(let j=0;j<640;j++){
      const a=j/320*Math.PI
      const x=l.x+l.c*l.a*Math.cos(a)+l.s*l.b*Math.sin(a)
      const z=l.z-l.s*l.a*Math.cos(a)+l.c*l.b*Math.sin(a)
      assert.ok(ground(x,z)>l.y)
    }
    assert.ok(ground(l.x,l.z)<l.y)
    assert.equal(floor(l.x,l.z),l.y)
    const f=new Flight(floor)
    f.p.set(l.x,l.y+.53,l.z);f.setPose();f.step({})
    assert.equal(f.ended,'接触水面')
  }
  for(const r of lakeRuns()){
    assert.equal(r.ended,'')
    assert.ok(r.minimumClearance>55&&r.secondsOverWater>14)
  }
})
test('All lookout cameras start above the ground and link to a valid departure',()=>{
  assert.ok(lookouts.length>=28)
  assert.equal(new Set(lookouts.map(s=>s.name)).size,lookouts.length)
  for(const {route,eye:[x,y,z]} of lookouts){
    assert.ok(routes[route])
    assert.ok(floor(x,z)<y)
  }
})
