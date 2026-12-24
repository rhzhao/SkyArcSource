import {Flight} from '../src/physics.js'
import {Controls,defaults} from '../src/controls.js'
import {groundSource} from '../src/ground.js'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const {floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const turn=[]
for(const code of ['KeyW','KeyS','KeyA','KeyD','KeyQ','KeyE']){
  const f=new Flight(floor,5),c=new Controls(defaults)
  f.acro=true;c.keys.add(code)
  let carry=0,t360
  for(let i=0;i<900&&!f.ended&&Math.abs(f.axisArc)<720;i++){
    carry=f.frame(c,null,1/60,carry)
    if(!t360&&Math.abs(f.axisArc)>=360)t360=f.time
  }
  assert.ok(Math.abs(f.axisArc)>=720&&Math.abs(f.q.w)>.998&&!f.ended)
  turn.push({code,axis:f.axisName,t360,t720:f.time,degrees:f.axisArc})
}
const events=[]
for(const scenario of ['takeoff','landing','flare']){
  const f=new Flight(floor,scenario==='takeoff'?2:7),c=new Controls(defaults)
  let carry=0,off
  for(let i=0;i<60*28&&!f.ended;i++){
    if(scenario==='takeoff'){
      c.keys.add('ShiftLeft')
      if(i===540)c.keys.add('KeyS')
      if(i===571)c.keys.delete('KeyS')
      if(f.agl>5&&f.gearCmd)f.setGear('up')
      if(!off&&f.agl>3&&!f.ground)off=f.time
      if(off&&f.gear===0)break
    }else{
      if(scenario==='flare'&&i===180)c.keys.add('KeyS')
      if(i===188)c.keys.delete('KeyS')
      if(f.touchdown){c.keys.add('ControlLeft');c.keys.add('Space')}
    }
    carry=f.frame(c,null,1/60,carry)
  }
  if(scenario==='takeoff')assert.ok(off&&f.gear===0&&!f.ended)
  else assert.equal(f.ended,'平稳着陆')
  events.push({scenario,off,touchdown:f.touchdown,end:f.time,speed:f.speed,gear:f.gear,result:f.ended})
}
console.log(JSON.stringify({turn,events},(_,x)=>typeof x==='number'?+x.toFixed(4):x,2))
