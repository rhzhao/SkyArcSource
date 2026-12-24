import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Flight,dt} from '../src/physics.js'
import {pilotCommand,leverPosition} from '../src/power.js'
import {audit} from './flightAudit.mjs'
const floor=()=>24
const run=(f,t,cmd)=>{for(let j=0;j<Math.round(t/dt);j++)f.step(cmd)}
const data=audit()
test('Four atmosphere layers, density limits and airspeed on either side of Mach one',()=>{
  const f=new Flight(floor,5)
  const {density}=f.api
  assert.equal(density(-900),density(-500))
  assert.equal(density(1e5),density(47000))
  assert.equal(density(NaN),density(0))
  assert.ok(Math.abs(density(0)-1.225)<1e-6)
  for(const n of [11000,20000,32000,47000]){
    assert.ok(density(n)>0&&density(n)<density(n-1))
    assert.ok(density(n-1)/density(n+1)<1.001)
  }
  let prev=f.cas
  assert.ok(f.mach<1)
  for(let i=0;i<720;i++){
    f.step()
    assert.ok(Math.abs(f.cas-prev)<.5)
    prev=f.cas
  }
  assert.ok(f.mach>1&&f.cas>f.eas)
})
test('Temperature changes take effect in flight, persist after reset and keep launch TAS',()=>{
  const f=new Flight(floor),rho=f.density,c=f.cas,m=f.mach
  assert.equal(f.setTemperature(NaN),false)
  for(const v of [20,-15]){
    assert.ok(f.setTemperature(v))
    f.step()
    assert.ok((f.density-rho)*v<0)
    f.reset()
    assert.equal(f.speed,275)
    assert.ok((f.mach-m)*v<0&&(f.cas-c)*v<0)
    assert.ok(Math.abs(f.speed/f.api.soundSpeed(f.p.y)-f.mach)<1e-5)
  }
})
test('Game fuel presets, gross mass, weight ceiling, roll and liftoff',()=>{
  const r=data.loadCases
  assert.deepEqual(r.map(c=>c.fuelKg),[2050,4500,8200])
  assert.deepEqual(r.map(c=>c.mass),[21750,24200,27900])
  assert.deepEqual(r.map(c=>c.limitG),[9,9,8])
  for(const row of r){
    assert.equal(row.ended,'')
    assert.ok(row.off>8&&row.off<row.clear3m&&row.clear3m<12)
  }
  assert.ok(r[2].rollInertia>1.5*r[0].rollInertia&&r[2].rollDeg<r[0].rollDeg)
  assert.ok(r[0].off<r[1].off&&r[1].off<r[2].off)
})
test('Fuel can change without a time step or pose reset. Wing pair drains before central tanks',()=>{
  const f=new Flight(floor)
  run(f,.8,{roll:.23})
  const body=[...f.state.slice(0,16)],clock=f.time
  assert.equal(f.setFuel(3),false)
  assert.ok(f.setFuel(2))
  assert.deepEqual([...f.state.slice(0,16)],body)
  assert.equal(clock,f.time)
  assert.deepEqual([...f.tanks],[1500,1500,2500,2700])
  const iz=f.inertia.z,cg=f.cg.z
  let used=0
  f.setThrottle(1.2)
  for(let i=0;i<720;i++){f.step();used+=dt*f.flow}
  assert.ok(f.tanks[0]===f.tanks[1]&&f.tanks[0]<1490)
  assert.deepEqual([...f.tanks.slice(2)],[2500,2700])
  assert.ok(f.inertia.z<iz&&f.cg.z!==cg)
  assert.ok(Math.abs(8200-f.fuelKg-used)<.18)
  assert.ok(f.n1>0&&f.n2>0&&f.egt>0&&f.ramDrag>0)
  assert.ok(Math.abs(f.grossThrust-f.ramDrag-f.netThrust)<.1)
  f.reset()
  assert.ok(f.fuelKg===8200&&!f.auto)
})
test('Empty tanks cut flow and leave glide dynamics and residual drag',()=>{
  const f=new Flight(floor)
  f.api.fuelLoad(.0005);f.read()
  f.setThrottle(1.2)
  run(f,6)
  assert.ok(f.starved&&f.flameout&&f.netThrust<0&&f.speed>0&&!f.ended)
  assert.equal(f.fuelKg,0);assert.equal(f.flow,0)
  assert.equal(f.setAuto(true),false)
})
test('Speed hold captures CAS and Mach with bounded transients',()=>{
  const [a,b]=data.speedHold
  assert.ok(a.active&&!a.ended&&a.unit==='kt CAS'&&a.largest<8&&Math.abs(a.final-a.target)<.6)
  assert.ok(b.active&&!b.ended&&b.unit==='Mach'&&b.largest<.012&&Math.abs(b.final-b.target)<.004)
})
test('Automatic throttle hands back the lever on key, slider, boost or touchdown',()=>{
  for(let i=0;i<=1200;i++){
    const v=i/1000
    assert.ok(Math.abs(v-leverPosition(pilotCommand(v)))<1e-6)
  }
  const f=new Flight(floor,2)
  assert.equal(f.setAuto(true),false)
  f.reset(7);f.setAuto(true)
  run(f,5)
  assert.ok(!f.auto&&f.ground&&f.groundFactor<.9)
  f.reset()
  for(const handoff of [()=>f.step({throttleRate:.45}),()=>f.setThrottle(.6),()=>f.toggleAfterburn()]){
    assert.ok(f.setAuto(true))
    run(f,.2)
    assert.ok(Math.abs(pilotCommand(f.throttle)-f.pla)<.0001)
    handoff()
    assert.equal(f.auto,false)
  }
})
test('Tap, sustained pull, and release keep solver load distinct from turn assistance',()=>{
  const f=new Flight(floor),b=new Flight(floor)
  b.assisted=false
  for(let i=1;i<=120;i++){
    f.step({pitch:1});b.step({pitch:1})
    if(i<=20)assert.deepEqual(f.state,b.state)
    if(i===60)assert.ok(Math.abs(f.pitch-b.pitch)<.006)
  }
  assert.ok(f.extraG>0&&b.extraG===0&&f.load===f.state[17])
  run(f,1.5)
  assert.equal(f.extraG,0)
})
test('High-speed neutral feedback avoids limit cycling, cruise holds speed with manual preset',()=>{
  const [raw,assisted]=data.trim
  assert.ok(!raw.ended&&!assisted.ended)
  assert.ok(assisted.max-assisted.min<.015&&assisted.min>.9&&assisted.max<1.15)
  assert.ok(assisted.max-assisted.min<raw.max-raw.min)
  const c=data.cruise
  assert.ok(!c.ended&&Math.abs(c.seconds-60)<1e-6&&Math.abs(c.speed-275)<1)
})
test('Mixed input and release give identical snapshots across five render rates',()=>{
  for(const a of data.clocks)assert.deepEqual([a.ended,a.ticks,a.maxDelta],['',240,0])
})
