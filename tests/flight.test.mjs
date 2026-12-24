import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {dt,Flight,gates,runway} from '../src/physics.js'
import {groundSource} from '../src/ground.js'
const {floor,ground,node,coast}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const advance=(f,seconds,input={})=>{for(let i=0;i<seconds/dt;i++)f.step(input);return f}
test('SkyArc original geometry is complete and addressable',()=>{
 for(const [name,triangles] of [['arc',22924],['gear',5568]]){
  const b=readFileSync(new URL('../assets/'+name+'.mesh',import.meta.url))
  const n=b.readUInt32LE(),ni=b.readUInt32LE(4)
  assert.equal(ni,triangles*3)
  assert.equal(b.length,8+32*n+ni*2)
  assert.ok(Math.max(...new Uint16Array(b.buffer,b.byteOffset+8+32*n,ni))<n)
 }
})
test('Native ISA and continuous lift through the smooth stall transition',()=>{
 const {api}=new Flight(floor)
 assert.ok(Math.abs(api.density(0)-1.225)<1e-4)
 assert.ok(Math.abs(api.density(11000)-.36392)<1e-4)
 assert.ok(Math.abs(api.density(11000)-api.density(11000.1))<.00001)
 // The new game wing is cambered, so its zero-angle lift is nonzero.
 const zero=api.lift(0)
 for(let i=0;i<=500;i++){
   const a=i/1000
   assert.ok(api.lift(a)>=zero&&api.lift(-a)<=zero)
   for(const dir of [-1,1])assert.ok(Math.abs(api.lift(dir*a+.001)-api.lift(dir*a))<12000)
 }
 assert.ok(api.lift(.4)>api.lift(.5))
})
test('RK4 free fall from rest and normalized quaternion',()=>{
 const f=new Flight(floor,2)
 f.p.y=500;f.gear=0;f.setPose()
 advance(f,.1)
 assert.ok(Math.abs(f.v.y+.980665)<.001)
 assert.ok(Math.abs(f.p.y-(500-9.80665*.005))<.001)
 assert.ok(Math.abs(f.q.length()-1)<1e-8)
})
test('One source for terrain triangles and runway contact',()=>{
 for(let x=1101;x<=1219;x+=7)for(let z=4571;z<7830;z+=12){
   assert.ok(runway(x,z));assert.ok(Math.abs(floor(x,z)-24)<1e-5)
 }
 for(let i=0;i<1000;i++){
   const x=i%1000,z=i*337%1000
   for(let t of [.25,.5,.75]){
     const expected=t<=.5?(1-2*t)*node(x,z)+t*(node(x+1,z)+node(x,z+1)):
       (1-t)*(node(x+1,z)+node(x,z+1))+(2*t-1)*node(x+1,z+1)
     // The sparse shoreline now adds a signed 4 m sample to the original triangle.
     const page=coast.index[z*1024+x]-1
     const k=page<0?0:2*((512+Math.floor(page/227)*9+t*8)*2048+page%227*9+t*8)
     const correction=page<0?0:((coast.bytes[k]*256+coast.bytes[k+1])-32768)/512
     assert.equal(ground((x+t-512)*32,(z+t-512)*32),expected+correction)
   }
 }
})
test('Cruise holds speed and remains close to initial altitude',()=>{
 const f=advance(new Flight(floor),60)
 assert.ok(Math.abs(f.p.y-1940)<25);assert.ok(Math.abs(f.speed-275)<2);assert.equal(f.ended,'')
})
test('Controls pull and push, turn both ways, throttle holds and clamps',()=>{
 for(const dir of [-1,1]){
   const f=advance(new Flight(floor),2,{pitch:dir})
   assert.ok((f.p.y-1940)*dir>10)
   const j=advance(new Flight(floor),3,{roll:dir})
   assert.ok((j.p.x-1420)*dir>3 && j.w.z*dir< -2)
 }
 const f=advance(new Flight(floor),.6,{power:1})
 const t=f.throttle
 advance(f,2);assert.equal(f.throttle,t)
 advance(f,3,{power:-1});assert.equal(f.throttle,0)
 advance(f,3,{power:1});assert.equal(f.throttle,1.2)
})
test('Takeoff, ground lock, auto and reversible manual gear',()=>{
 const f=new Flight(floor,2);assert.equal(f.setGear('up'),false)
 f.setGear('auto')
 let maxJump=0
 for(let i=0;i<18/dt;i++){
   const vy=f.v.y
   f.step({power:1,pitch:f.speed>80&&f.agl<4?.45:0})
   if(f.speed>60)maxJump=Math.max(maxJump,Math.abs(vy-f.v.y))
 }
 assert.equal(f.ended,'');assert.equal(f.ground,false);assert.equal(f.gear,0)
 assert.ok(maxJump<.5,'no fake upward velocity at rotation')
 assert.equal(f.setGear('down'),true);advance(f,.55)
 assert.ok(f.gear>0&&f.gear<1);f.setGear('up');advance(f,1.3);assert.equal(f.gear,0)
 f.setGear('down');advance(f,1.6);assert.equal(f.gear,1)
})
test('Landing and reset, missed gates and leaving the map',()=>{
 const f=advance(new Flight(floor,7),4.5)
 assert.ok(f.touchdown&&f.ground&&f.speed>90&&f.touchdown.vs<0)
 assert.equal(f.ended,'');assert.ok(f.compression.every(c=>c>0))
 f.throttle=0
 advance(f,22,{wheelBrake:true})
 assert.equal(f.ended,'平稳着陆');assert.ok(f.speed<1.5)
 f.reset(7);f.v.y=-15;f.setPose()
 advance(f,3);assert.equal(f.ended,'重着陆')
 f.reset(3);advance(f,27);assert.equal(f.ended,'错过光环')
 f.reset(0);f.p.x=15410;f.setPose();f.step();assert.equal(f.ended,'已飞出航区')
})
test('Entire timed course can be flown using just the game inputs',()=>{
 const f=new Flight(floor,3)
 for(let i=0;i<75/dt&&!f.ended;i++){
   const [x,y,z]=gates[f.gate]
   const t=Math.max(1.9,(f.p.z-z)/f.speed)
   const ax=(x-f.p.x-f.v.x*t)*2/(t*t),ay=(y-f.p.y-f.v.y*t)*2/(t*t)
   const bank=Math.max(-1,Math.min(1,Math.atan2(ax,9.81+ay)))
   f.step({roll:(bank-f.bank)*.85+f.w.z*.08,pitch:.009*Math.max(-7,Math.min(9,ay+(1-Math.cos(f.bank))*10))})
 }
 assert.equal(f.ended,'挑战完成');assert.equal(f.gate,8)
})
