import {test} from 'node:test'
import assert from 'node:assert/strict'
import * as T from 'three'
import {Flight} from '../src/physics.js'
import {MistPulse} from '../src/mistPulse.js'
import {Atmospherics,flowState} from '../src/vapour.js'

function fixedFlight(hz,profile,seconds){
  const pulse=new MistPulse(),flow={},samples=[]
  const f=new Flight(()=>0,12)
  for(let i=0;i<=seconds*hz;i++){
    const t=f.time=i/hz
    const [mach,sky=1,cloud=0]=profile(t)
    f.mach=mach;f.p.z=1000-t*340
    pulse.update(f,flowState(f,sky,cloud,flow))
    samples.push({t,mach,event:pulse.sequence,density:pulse.strength,shed:pulse.shed,shock:flow.shock})
  }
  return samples
}
test('One short, frame-rate independent condensation event even if held at Mach 1',()=>{
  for(const hz of [20,30,60,120]){
    const trace=fixedFlight(hz,t=>[Math.min(1,.95+.02*t)],14)
    const wet=trace.filter(i=>i.density>.24)
    assert.ok(wet.length>.56*hz&&wet.length<1.24*hz)
    assert.ok(wet.some(i=>i.mach===1&&i.density>.5))
    assert.equal(trace.at(-1).event,1)
    assert.ok(trace.filter(i=>i.t>4).every(i=>!i.density&&!i.shed))
    assert.ok(trace.some(i=>i.shed>.6&&i.density<.38))
  }
})
test('Rearm on a separate crossing or a distinct humid bank, without chattering',()=>{
  const passes=fixedFlight(60,t=>[t<3?.94+t*.04:t<6?1.06:Math.max(.92,1.06-(t-6)*.04)],11)
  assert.equal(passes.at(-1).event,2)
  assert.ok(passes.some(i=>i.t>4&&i.t<6&&i.shock>.95&&!i.density))
  const cloud=fixedFlight(60,t=>[1,0,t>4&&t<7||t>10?.97:0],14)
  assert.ok(cloud.every(i=>i.t<=4?!i.density:true))
  assert.equal(cloud.at(-1).event,2)
  const noisy=fixedFlight(60,t=>[1+.012*Math.sin(6*t),2],17)
  assert.equal(noisy.at(-1).event,1)
  assert.equal(noisy.at(-1).density,0)
})
test('Sea and high passes shed finite world-space wakes, freeze, and clear on reset',()=>{
  for(const route of [5,12])for(const low of [false,true]){
    const f=new Flight(()=>0,route),scene=new T.Scene(),root=new T.Group()
    const fx=new Atmospherics(scene,{u:{uFlow:{value:new T.Vector4()}},material:(v,s,uniforms,options)=>new T.ShaderMaterial({uniforms,...options})},root)
    let tail=false
    for(let i=1;i<=900;i++){
      f.step()
      if(i%4)continue
      fx.update(f,1/30,low,0,1,true,false)
      if(fx.pulse.shed>.6){
        assert.ok(fx.wake.geometry.instanceCount>25)
        assert.ok(fx.wake.data.array.every(Number.isFinite))
        const n=fx.wake.geometry.instanceCount
        assert.ok(n*8<=fx.wake.data.array.length)
        const saved=[fx.amount.x,...fx.surge.toArray(),fx.weather.w,n]
        fx.update(f,0,low,0,1,true,false)
        assert.deepEqual([fx.amount.x,...fx.surge.toArray(),fx.weather.w,fx.wake.geometry.instanceCount],saved)
        tail=true
      }
    }
    assert.ok(tail)
    assert.equal(fx.amount.x,0)
    assert.equal(fx.wake.geometry.instanceCount,0)
    assert.equal(fx.label,'超音速')
    assert.ok(fx.wave.visible)
    fx.reset()
    assert.ok(!fx.wave.visible&&!fx.fog.visible&&!fx.wake.mesh.visible)
    assert.equal(fx.pulse.sequence,0)
  }
})
