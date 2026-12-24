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
for(const [key,name,sign] of pairs)test('720° uninterrupted body rotation and chase continuity, '+key,()=>{
 const f=new Flight(floor,5),ctrl=new Controls(defaults),chase=new Chase()
 const last=new Quaternion(),current=new Quaternion(),eye=new Quaternion(),axis=new Vector3()
 chase.reset(f.q)
 f.acro=true;ctrl.keys.add(key)
 let arc=0,carry=0,crossings=0
 for(let i=0;i<720&&!f.ended&&crossings<2;i++){
   last.copy(f.q);eye.copy(chase.q)
   carry=f.frame(ctrl,null,1/60,carry)
   chase.follow(f.q,1/60)
   assert.ok(eye.angleTo(chase.q)<.065,'no reversal near vertical or inverted flight')
   assert.ok(Math.abs(f.q.length()-1)<1e-7)
   current.copy(last).invert().multiply(f.q)
   axis.set(current.x,current.y,current.z)
   const direction=name==='俯仰'?axis.x:name==='偏航'?-axis.y:-axis.z
   assert.ok(direction*sign>0)
   arc+=2*Math.atan2(axis.length(),current.w)
   if(arc>=2*Math.PI*(crossings+1)){
     crossings++
     assert.ok(f.q.angleTo(new Quaternion())<.055)
     assert.equal(f.axisName,name)
     assert.ok(Math.abs(f.axisArc-arc*sign*180/Math.PI)<.001)
   }
 }
 assert.equal(f.ended,'');assert.equal(crossings,2)
 ctrl.clear();f.acro=false;f.frame(ctrl,null,1/60,carry)
 assert.equal(f.activeAcro,false);assert.equal(f.axisName,'')
})
test('Normal game model can complete a full loop and continuous rolls with no special assist',()=>{
 for(const [key,index,sign] of [['pitch','x',1],['roll','z',-1]]){
   const f=new Flight(floor)
   let sum=0
   for(let i=0;i<2400&&sum<Math.PI*2&&!f.ended;i++){
     f.step({[key]:1});sum+=sign*f.w[index]*dt
   }
   assert.ok(sum>=Math.PI*2&&Math.abs(f.q.w)>.998)
   assert.equal(f.activeAcro,false)
 }
})
test('Acro never overrides ground steering, low approach, or brakes',()=>{
 const a=new Flight(floor,2),b=new Flight(floor,2)
 a.acro=true
 for(let i=0;i<120*6;i++){
   const cmd={power:1,yaw:.06}
   a.step(cmd);b.step(cmd)
   assert.equal(a.activeAcro,false);assert.deepEqual(a.state,b.state)
 }
 a.reset(7)
 while(a.agl>7.6&&!a.ended)a.step()
 a.acro=true;a.step({yaw:1})
 assert.equal(a.activeAcro,false)
})
test('Agy sample-and-hold matches frame duration at 30, 60 and 120 fps',()=>{
 for(const rate of [30,60,120]){
   const a=new Flight(floor),b=new Flight(floor),ctrl=new Controls(defaults)
   let carry=0,roll=0
   ctrl.keys.add('ShiftLeft');ctrl.keys.add('KeyD')
   for(let i=0;i<rate;i++){
     carry=a.frame(ctrl,null,1/rate,carry)
     roll+=(1-roll)*8.5/rate;b.throttle+=.45/rate
     for(let k=0;k<120/rate;k++)b.step({roll})
     assert.deepEqual(a.state,b.state)
   }
   assert.ok(Math.abs(a.time-1)<1e-7&&Math.abs(a.throttle-.64)<1e-7)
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
