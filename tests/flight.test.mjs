import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {atmosphere,dt,Body,Flight,gates,liftCoefficient,runway} from '../src/physics.js'
import {groundSource} from '../src/ground.js'
const {floor,ground,node}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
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
test('Atmosphere and smooth stall transition',()=>{
 assert.ok(Math.abs(atmosphere(0).rho-1.225)<1e-4)
 assert.ok(Math.abs(atmosphere(11000).rho-.36392)<1e-4)
 assert.ok(Math.abs(atmosphere(11000).rho-atmosphere(11000.1).rho)<.00001)
 for(let i=0;i<=500;i++){
   const a=i/1000
   assert.ok(Math.abs(liftCoefficient(a)+liftCoefficient(-a))<1e-6)
   assert.ok(Math.abs(liftCoefficient(a+.001)-liftCoefficient(a))<.02)
 }
})
test('Semi-implicit free fall and normalized quaternion',()=>{
 const b=new Body()
 b.w.set(.23,.11,-.2)
 for(let i=0;i<120;i++){b.force.setScalar(0);b.moment.setScalar(0);b.integrate(dt)}
 assert.ok(Math.abs(b.v.y+9.80665)<1e-7)
 assert.ok(Math.abs(b.p.y+9.80665*(1+dt)/2)<1e-6)
 assert.ok(Math.abs(b.q.length()-1)<1e-8)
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
     assert.equal(ground((x+t-512)*32,(z+t-512)*32),expected)
   }
 }
})
test('Cruise holds speed and remains close to initial altitude',()=>{
 const f=advance(new Flight(floor),60)
 assert.ok(Math.abs(f.p.y-1940)<25);assert.ok(Math.abs(f.speed-153)<2);assert.equal(f.ended,'')
})
test('Controls pull and push, turn both ways, throttle holds and clamps',()=>{
 for(const dir of [-1,1]){
   const f=advance(new Flight(floor),2,{pitch:dir})
   assert.ok((f.p.y-1940)*dir>10)
   const j=advance(new Flight(floor),3,{roll:dir})
   assert.ok((j.p.x-1420)*dir>12)
 }
 const f=advance(new Flight(floor),.6,{power:1})
 const t=f.throttle
 advance(f,2);assert.equal(f.throttle,t)
 advance(f,3,{power:-1});assert.equal(f.throttle,0)
 advance(f,3,{power:1});assert.equal(f.throttle,1)
})
test('Takeoff, ground lock, auto and reversible manual gear',()=>{
 const f=new Flight(floor,2);assert.equal(f.setGear('up'),false)
 advance(f,45);assert.equal(f.ground,false);assert.equal(f.gear,0)
 assert.equal(f.setGear('down'),true);advance(f,.55)
 assert.ok(f.gear>0&&f.gear<1);f.setGear('up');advance(f,1.3);assert.equal(f.gear,0)
 f.setGear('down');advance(f,1.4);assert.equal(f.gear,1)
})
test('Landing and reset, missed gates and leaving the map',()=>{
 const f=new Flight(floor)
 f.p.set(1160,26.01,7300);f.v.set(0,-2,-87);f.gear=1
 f.step();assert.equal(f.ended,'平稳着陆')
 f.reset(3);advance(f,27);assert.equal(f.ended,'错过光环')
 f.reset(0);f.p.x=15410;f.step();assert.equal(f.ended,'已飞出航区')
})
test('Entire timed course can be flown using just the game inputs',()=>{
 const f=new Flight(floor,3)
 for(let i=0;i<75/dt&&!f.ended;i++){
   const [x,y,z]=gates[f.gate]
   f.step({roll:((x-f.p.x)/Math.max(2,(f.p.z-z)/f.speed)-f.v.x)/13,pitch:.009*(y-f.p.y)-f.v.y/33})
 }
 assert.equal(f.ended,'挑战完成');assert.equal(f.gate,8)
})
