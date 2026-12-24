import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {pilotCommand,sliderCommand,moveThrottle} from '../src/power.js'
import {Flight,dt} from '../src/physics.js'
import {Controls,defaults} from '../src/controls.js'
import {groundSource} from '../src/ground.js'
import {Maritime,ferryPose} from '../src/maritime.js'
import {swellHeight} from '../src/swells.js'
import {seaGrid} from '../src/tide.js'
const {floor,ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const tick=(f,n)=>{for(let i=0;i<n;i++)f.step()}
test('Throttle is strictly increasing and does not blend the second stage below the new detent',()=>{
  let previous=-1
  for(let i=0;i<=1200;i++){
    const v=pilotCommand(i/1000)
    assert.ok(v>previous&&v<=1)
    if(i<=1000)assert.ok(v<=.8)
    else assert.ok(v>.805)
    previous=v
  }
  assert.equal(Math.fround(previous),1)
  assert.equal(sliderCommand(100/120),1)
  assert.equal(sliderCommand(.85),1)
  assert.equal(sliderCommand(1),1.2)
  assert.equal(sliderCommand(0),0)
})
test('Afterburn changes solved thrust and speed, including half-stage, decay and reset',()=>{
  const f=[1,1.1,1.2].map(level=>{
    const f=new Flight(floor)
    f.throttle=level;tick(f,480)
    assert.ok(!f.ended)
    assert.ok(Math.abs(f.afterburn-(level-1)*5)<.001)
    return f
  })
  for(let i=0;i<2;i++){
    assert.ok(f[i].speed+1<f[i+1].speed)
    assert.ok(f[i].state[35]<f[i+1].state[35])
  }
  const b=f[2]
  b.toggleAfterburn();tick(b,1)
  assert.ok(b.throttle===1&&b.afterburn>0&&b.afterburn<1)
  tick(b,300);assert.equal(b.afterburn,0)
  b.toggleAfterburn();tick(b,180);b.reset()
  assert.equal(b.afterburn,0);assert.equal(b.throttle,.314)
})
test('Keyboard and trigger pass through the notch and hold on release at three frame rates',()=>{
  for(const hz of [30,60,120]){
    const f=new Flight(floor),c=new Controls(defaults)
    f.throttle=.98
    c.keys.add('ShiftLeft')
    const advance=()=>moveThrottle(f,c.sample(1/hz).throttleRate,1/hz)
    for(let i=0;i<Math.round(hz*.12);i++)advance()
    assert.equal(f.throttle,1)
    c.clear();advance()
    const buttons=Array.from({length:11},(_,i)=>({pressed:false,value:i===7?.9:0}))
    c.poll({buttons,axes:[0,0,0,0]},()=>assert.fail())
    for(let i=0;i<hz;i++)advance()
    c.clear();advance();assert.equal(f.throttle,1.2)
    c.keys.add('ControlLeft')
    for(let i=0;i<Math.round(hz*.52);i++)advance()
    assert.equal(f.throttle,1)
  }
})
test('Wind route and original low pass stay clear of the towers and the ferry remains afloat',()=>{
  const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
  const light={u:{uTime:{value:0},uSun:{value:new T.Vector3(.3,.8,.25)}},material:()=>new T.MeshBasicMaterial()}
  const scene=new T.Scene(),m=new Maritime(scene,light,ground,random)
  assert.equal(m.towers.length,27)
  for(const [x,z] of m.towers)assert.ok(ground(x,z)<-18)
  for(let i=0;i<1700;i++){
    const {x,z}=ferryPose(i)
    assert.ok(ground(x,z)<-8&&floor(x,z)===0)
  }
  for(const route of [8,11,12]){
    const f=new Flight(floor,route)
    for(let j=0;j<18/dt;j++){
      f.step()
      for(const [x,z] of m.towers)assert.ok(Math.hypot(x-f.p.x,z-f.p.z)>95)
      assert.ok(!f.ended)
      if(j%30===0){light.u.uTime.value=f.time;m.update(f.p,j>900)}
    }
  }
})
test('The wave mesh is world-anchored and the shared swell is bounded and continuous',()=>{
  const p=seaGrid().attributes.position
  assert.equal(p.count,513**2)
  for(let j=0;j<5000;j++){
    const x=j*8.7,z=j*2.4,t=j*.173
    const height=swellHeight(x,z,t)
    assert.ok(Math.abs(height)<=.97001)
    assert.ok(Math.abs(swellHeight(x,z,t+.01)-height)<.012)
  }
})
