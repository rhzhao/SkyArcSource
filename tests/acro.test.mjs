import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Flight,dt} from '../src/physics.js'
import {Controls,defaults} from '../src/controls.js'
import {Chase} from '../src/chase.js'
import {flowState} from '../src/vapour.js'
import {Wake} from '../src/wake.js'
import {readFileSync} from 'node:fs'
import {groundSource} from '../src/ground.js'
import {Scene,MeshBasicMaterial,Quaternion,Vector3} from 'three'
const {floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const pairs=[['KeyW','俯仰',-1],['KeyS','俯仰',1],['KeyA','滚转',-1],['KeyD','滚转',1],['KeyQ','偏航',-1],['KeyE','偏航',1]]
for(const [key,name,sign] of pairs)test('Default continuous 720° body rotation, controller and chase continuity, '+key,()=>{
 for(const rate of [30,60,120]){
   const f=new Flight(floor),ctrl=new Controls({...defaults}),chase=new Chase()
   const last=new Quaternion(),delta=new Quaternion(),eye=new Quaternion(),v=new Vector3()
   chase.reset(f.q);ctrl.keys.add(key)
   let arc=0,carry=0,crossings=0,previous=0
   for(let i=0;i<rate*24&&!f.ended&&crossings<2;i++){
     last.copy(f.q);eye.copy(chase.q)
     carry=f.frame(ctrl,null,1/rate,carry)
     chase.follow(f.q,1/rate)
     assert.ok(eye.angleTo(chase.q)*rate<4.2,'no reversal through vertical or inverted')
     assert.ok(Math.abs(f.q.length()-1)<1e-7)
     delta.copy(last).invert().multiply(f.q)
     v.set(delta.x,delta.y,delta.z)
     const direction=name==='俯仰'?v.x:name==='偏航'?-v.y:-v.z
     // Project the actual per-frame quaternion log onto the commanded axis.
     // Pure roll retains agy gravity drift, so summing all angular motion
     // would overcount and comparing just the compass would miss the roll.
     if(v.length()>1e-10)arc+=sign*direction*2*Math.atan2(v.length(),delta.w)/v.length()
     assert.ok(arc>=previous-.001,'no reverse jumps');previous=arc
     if(arc>=2*Math.PI*(crossings+1)){
       crossings++
       assert.ok(f.q.angleTo(new Quaternion())<.16,'recovers initial attitude within roll drift and one rendered frame')
       assert.equal(f.axisName,name)
       assert.ok(Math.abs(f.axisArc-arc*sign*180/Math.PI)<.25,'HUD tracks measured rotation')
     }
   }
   assert.equal(f.ended,'');assert.equal(crossings,2)
   assert.ok(f.sas)
   ctrl.clear()
   for(let i=0;i<rate*1.5;i++)carry=f.frame(ctrl,null,1/rate,carry)
   assert.ok(f.turn.length()<.0001,'rate returns to native')
   f.reset()
   assert.equal(f.axisName,'');assert.equal(f.axisArc,0)
 }
})
test('All small inputs and even full rolls keep the exact original WebAssembly response',()=>{
 for(const cmd of [{pitch:.6,yaw:-.78,roll:.14},{pitch:-.6,yaw:.78},{roll:1},{roll:-1}]){
   const a=new Flight(floor),b=new Flight(floor)
   for(let j=0;j<360;j++){
     a.step(cmd)
     b.api.step(cmd.pitch||0,cmd.roll||0,cmd.yaw||0,b.throttle,0,0,0,1,dt)
     assert.deepEqual(a.state,b.state)
   }
 }
})
test('Ground steering, liftoff, flare and brakes cannot be overridden by full controls',()=>{
 for(const route of [2,7]){
   const a=new Flight(floor,route),b=new Flight(floor,route)
   for(let i=0;i<120;i++){
     a.step({yaw:1,pitch:1,wheelBrake:true})
     b.api.step(1,0,1,b.throttle,0,1,1,1,dt)
     assert.deepEqual(a.state,b.state)
     assert.equal(a.turn.lengthSq(),0)
   }
 }
})
test('Outer pitch ramps smoothly both ways and changes the trajectory without forcing speed',()=>{
 for(const sign of [-1,1]){
   let last=0
   for(const n of [.60,.65,.70,.75,.80,.85,.90,.95,1]){
     const f=new Flight(floor)
     for(let i=0;i<120;i++)f.step({pitch:sign*n})
     assert.ok(f.pitch*sign>last)
     last=f.pitch*sign
     assert.ok(sign*f.v.y>10&&Math.abs(f.aoa)<.16)
   }
   const native=new Flight(floor)
   native.assisted=false
   for(let i=0;i<120;i++)native.step({pitch:sign})
   const gain=(last-sign*native.pitch)*180/Math.PI
   assert.ok(gain>5&&gain<7)
 }
 // An augmented substep is a rotation only, preserving kinetic energy
 // and the direction of the airflow relative to the body.
 const a=new Flight(floor),b=new Flight(floor)
 for(let i=0;i<72;i++){
   a.step({pitch:1,yaw:-1})
   b.step({pitch:1,yaw:-1})
 }
 assert.ok(a.turn.length()>.03)
 a.step({pitch:1,yaw:-1})
 b.assisted=false;b.step({pitch:1,yaw:-1})
 assert.ok(a.q.angleTo(b.q)>1e-5)
 assert.ok(Math.abs(a.speed-b.speed)<.0001)
 assert.ok(a.v.clone().applyQuaternion(a.inverse).distanceTo(b.v.clone().applyQuaternion(b.inverse))<.0001)
})
test('Rapid input reversals and mixed axes stay finite and release without a latch',()=>{
 const f=new Flight(floor,5),q=new Quaternion()
 for(let i=0;i<120*8;i++){
   q.copy(f.q)
   f.step({pitch:Math.sign(Math.sin(i*.04)),yaw:Math.cos(i*.012),roll:Math.sin(i*.021)})
   assert.ok(f.q.angleTo(q)<.065)
   assert.ok(f.turn.length()<1.02)
   assert.equal(f.ended,'')
 }
 for(let i=0;i<180;i++)f.step()
 assert.equal(f.turn.lengthSq(),0)
})
test('120 Hz control integration matches physical steps at 30, 60 and 120 fps',()=>{
 for(const rate of [30,60,120]){
   const a=new Flight(floor),b=new Flight(floor),ctrl=new Controls(defaults)
   let carry=0,roll=0
   ctrl.keys.add('ShiftLeft');ctrl.keys.add('KeyD')
   for(let i=0;i<rate;i++){
     carry=a.frame(ctrl,null,1/rate,carry)
     for(let k=0;k<120/rate;k++){roll+=(1-roll)*8.5*dt;b.step({roll,throttleRate:.45})}
     assert.deepEqual(a.state,b.state)
   }
   assert.ok(Math.abs(a.time-1)<1e-7&&Math.abs(a.throttle-.764)<1e-7)
 }
})
test('A short pull on approach reduces sink and braking brings the aircraft to a stop',()=>{
 const a=new Flight(floor,7),b=new Flight(floor,7),c=new Controls(defaults)
 let carry=0
 for(let i=0;i<60*26&&!a.ended;i++){
   if(i===180)c.keys.add('KeyS')
   if(i===188)c.keys.delete('KeyS')
   if(a.touchdown){c.keys.add('ControlLeft');c.keys.add('Space')}
   carry=a.frame(c,null,1/60,carry)
   if(!b.touchdown){b.step();b.step()}
 }
 assert.ok(a.touchdown.vs>b.touchdown.vs+2&&Math.abs(a.touchdown.vs)<3)
 assert.equal(a.ended,'平稳着陆')
})
test('Humidity, lift and shock optics are separate from the angle of bank',()=>{
 const f={speed:322,mach:1,load:1,bank:Math.PI*.48,aoa:.012,ground:false}
 assert.equal(flowState(f,1,0).wing,0)
 assert.equal(flowState(f,0,0).cone,0)
 assert.ok(flowState(f,2,0).cone>.95)
 assert.ok(flowState(f,1,.95).wing>.25)
 f.mach=1.4
 const dry=flowState(f,0,0)
 assert.ok(dry.shock>.98&&dry.cone===0&&dry.slope>0)
 f.slip=1.54;f.mach=1.012
 assert.equal(flowState(f,2,1).shock+flowState(f,2,1).cone,0)
 f.slip=0
 f.mach=.72;f.load=-5
 assert.ok(flowState(f,2,0).wing>.94&&flowState(f,2,0).shock===0)
 f.ground=true;f.mach=1.01
 const parked=flowState(f,2,1)
 assert.equal(parked.shock+parked.wing+parked.cone,0)
})
test('High and low wake buffers stay bounded, decay after exit and never span a teleport',()=>{
 const w=new Wake(new Scene(),{material:()=>new MeshBasicMaterial()})
 const f=new Flight(floor)
 for(const low of [false,true]){
   w.reset()
   const storage=w.data.array
   for(let i=0;i<240;i++){
     f.step();f.step();w.update(f,1/60,low,1,1,true)
   }
   assert.ok(w.geometry.instanceCount>50&&w.geometry.instanceCount*8<=storage.length)
   assert.ok(storage.every(Number.isFinite))
   for(let i=0;i<125;i++){
     f.step();f.step();w.update(f,1/60,low,0,.13,true)
   }
   assert.equal(w.mesh.visible,false)
   assert.equal(w.data.array,storage)
   f.p.x+=400;f.time+=.02;w.update(f,.02,low,1,1,true)
   assert.equal(w.geometry.instanceCount,0)
 }
})
test('Preset 06 passes through Mach 1, preset 09 follows open water',()=>{
 const a=new Flight(floor,5),b=new Flight(floor,8)
 let first=0
 for(let i=0;i<120*18;i++){
   a.step();b.step()
   if(!first&&a.mach>1)first=a.time
   assert.equal(floor(b.p.x,b.p.z),0)
 }
 assert.ok(first>4&&first<5.5&&a.mach>1.12&&b.agl>35)
})
