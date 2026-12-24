import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {sprayPower,sprayFlow,SeaPass,emitPass} from '../src/seaPass.js'
import {FlightSpray} from '../src/flightSpray.js'
import {buildRadiance} from '../src/irradiance.js'
import {groundSource} from '../src/ground.js'
import {shellRoof} from '../src/shellRoof.js'
import {setup} from './detail.mjs'

const flight=(roll=0,pitch=0,yaw=0,vertical=0)=>({
  p:new T.Vector3(137,7,8850),v:new T.Vector3(0,vertical,-240),
  q:new T.Quaternion().setFromEuler(new T.Euler(pitch,yaw,roll,'YXZ'))
})
const flow=(...args)=>sprayFlow(flight(...args),240,sprayPower(7,240,-36))
test('The lower wing entrains more spray, including when the plane is inverted',()=>{
  const level=flow(),right=flow(-.63),left=flow(.63)
  assert.equal(level.x,level.y)
  assert.ok(left.x>left.y*2&&right.y>right.x*2)
  assert.equal(left.x,right.y)
  assert.equal(left.y,right.x)
  assert.ok(Math.abs(flow(Math.PI+.63).x-left.x)<1e-6)
  assert.ok(Math.abs(flow(Math.PI/2).x-flow(Math.PI/2).y)<1e-6)
  assert.ok(flow(0,.21).w>flow().w&&flow(0,-.21).w<flow().w)
  assert.ok(flow(0,0,0,-13).w>flow(0,0,0,13).w)
  assert.equal(flow(0,0,-.4).z,-flow(0,0,.4).z)
})
function run(hz,angle=0){
  const p=new SeaPass(()=>-40),f=flight(angle)
  for(let i=0;i<=hz*3;i++){
    f.p.z=8850-240*i/hz
    p.tick(i/hz,f)
  }
  return p
}
test('Airborne packets keep their birth, position and bank across frames and refresh rates',()=>{
  const list=(p,t=3)=>{
    const packets=[]
    emitPass(p,t,(...args)=>packets.push(args))
    return packets
  }
  const p=run(30,.51),a=list(p),b=list(run(120,.51))
  assert.ok(a.length>550&&a.length<576)
  assert.equal(a.length,b.length)
  a.forEach((row,i)=>row.forEach((v,j)=>assert.ok(Math.abs(v-b[i][j])<1e-6)))
  const f=flight(-.51);f.p.z=8850-240*3.12;p.tick(3.12,f)
  const after=list(p,3.12)
  assert.ok(after[0][0]>137&&after[1][0]<137)
  assert.ok(after[0][6]>after[1][6])
  assert.ok(after[100][0]>137&&after[101][0]<137)
  assert.ok(after[100][6]<after[101][6])
  // Old spray is advected in the old launch frame.
  const old=a[168]
  assert.deepEqual(after.find(row=>row[5]===old[5]&&row[11]===old[11]),old)
})
test('Sheets, drops and mist keep bounded buffers, freeze and empty on reset',()=>{
  const scene=new T.Scene()
  const sprays=new FlightSpray(scene,{material:()=>new T.MeshBasicMaterial()})
  const p=run(60),eye=new T.Vector3(140,18,8180)
  sprays.update(p,3,eye)
  const [sheet,drops,fog]=sprays.layers.map(l=>l.geometry)
  assert.ok(sheet.index.count>300&&sheet.instanceCount>500)
  assert.equal(drops.instanceCount,16*sheet.instanceCount)
  assert.equal(fog.instanceCount,2*sheet.instanceCount)
  for(const layer of sprays.layers){
    const a=layer.geometry.attributes.birth,bytes=a.array.slice()
    assert.ok(a.array.every(Number.isFinite)&&a.count>=sheet.instanceCount)
    sprays.update(p,3,eye)
    assert.deepEqual(bytes,a.array)
  }
  p.clear();sprays.update(p,3,eye)
  assert.ok(sprays.layers.every(l=>!l.visible&&l.geometry.instanceCount===0))
})
test('Altitude cut-off and land block the pressure source at either bank angle',()=>{
  for(const a of [-.53,.53]){
    for(const [ground,y] of [[4,6],[-40,20],[-33,21]]){
      const p=new SeaPass(()=>ground),f=flight(a);f.p.y=y
      for(let i=0;i<20;i++){
        f.p.z-=4
        p.tick(i/60,f)
      }
      assert.equal(p.count,0)
      emitPass(p,.32,()=>assert.fail('Dry/above-limit spray'))
    }
  }
})
test('The three closed shell vaults have valid positions, normals and indices',()=>{
  for(let j=0;j<3;j++){
    const geo=shellRoof(j),{position,normal}=geo.attributes
    assert.ok(position.array.every(Number.isFinite)&&normal.array.every(Number.isFinite))
    const edges=new Map()
    for(let i=0;i<geo.index.count;i+=3)for(let j=0;j<3;j++){
      const a=geo.index.getX(i+j),b=geo.index.getX(i+(j+1)%3)
      assert.ok(a<position.count&&a!==b)
      const key=Math.min(a,b)+':'+Math.max(a,b)
      edges.set(key,(edges.get(key)||0)+1)
    }
    assert.ok([...edges.values()].every(n=>n===2))
  }
})
test('Real pier buildings participate in city reflection columns and diffuse probes',()=>{
  const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
  const {city,airport,blocks}=setup(),{pier,surfClub}=city.userData.strand
  assert.equal(pier.shops,14)
  assert.equal(surfClub.cabins,16)
  assert.ok(pier.length>220&&pier.piers>110&&pier.shells===3)
  assert.ok(blocks.some(([x,z,,,top])=>x===1508&&z>455&&top>30))
  assert.ok(ground(1813,316)>0&&ground(1850,291)<0&&ground(1914,286)>0)
  const u={uRoofField:{},uIrradiance:{},uHasField:{}}
  const stats=buildRadiance({u},ground,[city,airport])
  assert.equal(u.uHasField.value,1)
  assert.ok(stats.objects>2000&&stats.cells>20000&&stats.bytes<18*1024*1024)
  const roof=u.uRoofField.value.image,field=u.uIrradiance.value.image
  const get=(x,z)=>roof.data[(Math.floor((x-512)/4)+Math.floor((z+5632)/4)*roof.width)*4+3]
  assert.ok(get(1493,318)>0&&get(1523,330)>0)
  assert.equal(get(1508,415),0)
  const probe=(x,z,band)=>field.data[4*(Math.floor((x-512)/16)+(Math.floor((z+5632)/16)+band*864)*field.width)+3]
  assert.ok(probe(1508,323,0)>probe(1508,323,2))
  assert.equal(probe(1508,645,0),0)
  assert.equal(field.width*field.height,stats.probes)
  assert.ok(field.data.some((v,i)=>i%4===3&&v>128))
})
