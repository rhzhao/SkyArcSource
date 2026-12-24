import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {Controls,defaults,stickDelta} from '../src/controls.js'
import {Flight,dt} from '../src/physics.js'
import {groundSource} from '../src/ground.js'
import {fittings} from '../src/airframe.js'
const {floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' vs '+b)
test('agy keyboard axis, aliases, release and opposite inputs at 120 Hz',()=>{
 const c=new Controls(defaults)
 for(const [key,alias,field,sign] of [['KeyW','ArrowUp','pitch',-1],['KeyS','ArrowDown','pitch',1],['KeyA','ArrowLeft','roll',-1],['KeyD','ArrowRight','roll',1],['KeyE',null,'yaw',1],['KeyQ',null,'yaw',-1]]){
  c.clear();c.keys.add(key)
  if(alias)c.keys.add(alias)
  near(c.sample(dt)[field],sign*8.5*dt)
  c.keys.clear()
  near(c.sample(dt)[field],sign*8.5*dt*(1-8.5*dt))
 }
 c.clear();for(const key of ['KeyA','KeyD','KeyW','KeyS'])c.keys.add(key)
 near(c.sample(dt).roll,0);near(c.sample(dt).pitch,0);near(c.out.throttleRate,0)
})
test('Shift, Ctrl, = and minus slew at 45 percentage points/s, release holds',()=>{
 const c=new Controls(defaults),f=new Flight(floor)
 for(const [key,dir] of [['ShiftLeft',1],['ControlRight',-1],['Equal',1],['Minus',-1]]){
   const v=f.throttle;c.keys.add(key)
   for(let i=0;i<60;i++)f.step(c.sample(dt))
   c.clear()
   for(let i=0;i<30;i++)f.step(c.sample(dt))
   near(f.throttle,v+dir*.225)
 }
})
test('Brakes are independent. Manual flight responds differently from SAS on release',()=>{
 const c=new Controls(defaults),a=new Flight(floor),b=new Flight(floor),d=new Flight(floor)
 c.keys.add('Space')
 for(let i=0;i<240;i++){
   a.step(c.sample(dt));b.step({airbrake:true});d.step({})
 }
 near(a.speed,d.speed);assert.ok(b.speed<a.speed-10)
 const ground=new Flight(floor,2)
 for(let i=0;i<90;i++)ground.step(c.sample(dt))
 assert.ok(ground.speed<.025) // wheel spring settles after spawn
 const manual=new Flight(floor),stabilized=new Flight(floor)
 manual.sas=false
 for(let i=0;i<360;i++){
  const input={roll:i<32?.65:0}
  manual.step(input);stabilized.step(input)
 }
 assert.ok(Math.abs(manual.bank)>Math.abs(stabilized.bank)+.12)
})
test('Touch uses independent, normalized 14% travel and reversible pitch',()=>{
 const c=new Controls({...defaults})
 stickDelta(70,28,1000,400,1,true,c.touch)
 near(c.sample(dt).roll,.5);near(c.out.pitch,.5)
 c.opts.reverse=1;near(c.sample(dt).pitch,-.5)
 stickDelta(200,100,1000,400,1,true,c.touch)
 near(c.sample(dt).roll,1);near(c.out.pitch,-1)
 stickDelta(16,0,100,100,1,false,c.touch)
 near(c.sample(dt).roll,.5)
 c.clear();near(c.sample(dt).roll,0)
})
test('Gamepad dead zone, edge events, analogue triggers and disconnect',()=>{
 const c=new Controls(defaults)
 const pad={axes:[.08,.54,-1,0],buttons:Array.from({length:8},()=>({pressed:false,value:0}))}
 const events=[],edge=i=>events.push(i)
 pad.buttons[0].pressed=true;pad.buttons[7].value=.8
 c.poll(pad,edge);c.poll(pad,edge)
 assert.deepEqual(events,[0])
 near(c.sample(dt).roll,0);near(c.out.pitch,.5);near(c.out.yaw,-1);near(c.out.throttleRate,.44)
 c.poll(null,edge);near(c.sample(dt).pitch,0);near(c.out.throttleRate,0)
})
test('Classic mapping, forest route and finite batched exterior geometry',()=>{
 const c=new Controls({...defaults,profile:1})
 c.keys.add('KeyW');c.keys.add('KeyA')
 near(c.sample(dt).pitch,0);near(c.out.roll,0);near(c.out.throttleRate,.41)
 const f=new Flight(floor,4)
 for(let i=0;i<120*30;i++)f.step({})
 assert.equal(f.ended,'')
 const g=fittings()
 assert.ok(g.index.count>60000)
 for(const a of Object.values(g.attributes))assert.ok(a.array.every(Number.isFinite))
 assert.ok(g.index.array.every(i=>i<g.attributes.position.count))
})
test('Optional tilt neutral and dead zone reset cleanly on pause',()=>{
 const c=new Controls(defaults)
 c.tilt.enabled=true
 c.tilt.move({beta:33,gamma:3})
 c.tilt.move({beta:33.6,gamma:3})
 near(c.sample(dt).pitch,0)
 c.tilt.move({beta:53,gamma:4})
 assert.ok(c.sample(dt).pitch>.5)
 near(c.out.roll,0)
 c.clear()
 near(c.sample(dt).pitch,0)
})
test('Standing start in agy preset permits manual retraction after liftoff',()=>{
 const c=new Controls(defaults),f=new Flight(floor,2)
 f.throttle=f.power=0;f.setGear('down')
 c.keys.add('ShiftLeft')
 for(let i=0;i<120*14;i++){
   if(i===1080)c.keys.add('KeyS')
   if(i===1142)c.keys.delete('KeyS')
   f.step(c.sample(dt))
 }
 assert.ok(!f.ground&&!f.ended)
 assert.equal(f.gear,1);assert.equal(f.setGear('up'),true)
 for(let i=0;i<200;i++)f.step(c.sample(dt))
 assert.equal(f.gear,0)
})
