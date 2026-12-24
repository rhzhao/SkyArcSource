// This module is bundled in memory with the original 0.7.4 modules.
// There are no equations shared with the Rust port.
import {Flight,dt,fuelPresets,routes} from 'sky-web/physics.js'
import {groundSource} from 'sky-web/ground.js'
import {Controls,defaults} from 'sky-web/controls.js'
import {sprayFlow,sprayPower} from 'sky-web/seaPass.js'
import terrain from 'sky-web/terrain.bin'

const {ground,floor,node,coast}=groundSource(terrain)
globalThis.skyTerrain=()=>{
  const grid=new Uint8Array(1025*1025*2),view=new DataView(grid.buffer)
  for(let z=0;z<=1024;z++)for(let x=0;x<=1024;x++)
    view.setUint16((x+1025*z)*2,(node(x,z)+256)*16,true)
  const lines=['zone,x,z,bed,floor']
  for(const [key,x,z] of [['east',3682,1321],['south',212,11704],['inlet',1100,-2464],['island',2380,3500],['quay',3020,158],['cape',1192,354],['sands',1570,347],['lagoon',1848,295]]){
    for(let j=-16;j<16;j++)for(let i=-24;i<24;i++){
      const u=x+i*8+.375,v=z+j*8+.625
      lines.push([key,u,v,ground(u,v),floor(u,v)])
    }
  }
  for(const [x,z] of [[1160,7940],[137,9380],[-6800,4340],[8920,-7930],[16384,16384],[-16384,-16384]])
    lines.push(['special',x,z,ground(x,z),floor(x,z)])
  return {'heights.u16':grid,'littoral.rg8':coast.bytes,'checkpoints.csv':lines.join('\n')+'\n'}
}
const events={
  hold:f=>f.setAuto(!f.auto),up:f=>f.setGear('up'),down:f=>f.setGear('down'),
  auto:f=>f.setGear('auto'),boost:f=>f.toggleAfterburn(),sas:f=>{f.sas=!f.sas},
  light:f=>f.setFuel(0),heavy:f=>f.setFuel(2),standard:f=>f.setFuel(1),
  warm:f=>f.setTemperature(20),cold:f=>f.setTemperature(-15)
}
const status={'':0,'接触水面':1,'已飞出航区':2,'机身触地':3,'触及地面':3,'重着陆':4,'平稳着陆':5}
const check=(ok,txt)=>{if(!ok)throw Error(txt)}

function record(name,source){
  const [header,...rows]=source.trim().split(/\r?\n/).map(r=>r.split(','))
  const [version,route,count,x,y,z,hdg,speed,lever,level,preset,temperature,assist]=header
  const id=+route-1,r=routes[id]
  check(version==='skyarc-1'&&dt===1/120&&r,'wrong project or route')
  check([x,y,z,hdg,speed,lever].every((v,i)=>+v===[...r.at,-r.yaw*180/Math.PI,r.speed,r.throttle][i]),'launch changed')
  let samples=0,bedMax=-Infinity,highestBank=0,minAltitude=Infinity
  function referenceFloor(u,v){
    const result=floor(u,v)
    samples++
    check(Number.isFinite(result),'invalid elevation')
    if(+route===16)check(result===0,'non-sea point in benchmark')
    return result
  }
  const f=new Flight(referenceFloor,id)
  f.fuelPreset=+preset; f.temperature=+temperature;f.assisted=!!+assist
  check(Number.isFinite(fuelPresets[f.fuelPreset]),'fuel')
  f.reset(id)
  const controls=new Controls({...defaults})
  const data=new Uint8Array(24+Number(count)*(4+96*8))
  const view=new DataView(data.buffer)
  data.set(Array.from('SKY08R01',c=>c.charCodeAt(0)))
  let off=8
  function word(v){view.setUint32(off,v,true);off+=4}
  word(120);word(96);word(+count);word(+route)
  let current=0
  for(let i=0;i<+count;i++){
    check(!f.ended,name+' ended before '+i+' '+f.ended)
    if(current+1<rows.length&&+rows[current+1][0]===i)current++
    const [at,pitch,roll,yaw,keys,event]=rows[current]
    if(+at===i){
      controls.keys.clear()
      for(const k of keys.split('+'))if(k!=='-')controls.keys.add(({plus:'ShiftLeft',minus:'ControlLeft',space:'Space'})[k]||'Key'+k)
      Object.assign(controls.touch,{pitch:+pitch,roll:+roll,yaw:+yaw})
      if(event!=='-')events[event](f)
    }
    const cmd=controls.sample(dt)
    f.step(cmd)
    const {x,y,z}=f.p,speed=Math.hypot(f.v.x,f.v.z)
    const bed=ground(x,z)
    if(+route===16)check(bed<=-2.1,'traversed shallow water')
    bedMax=Math.max(bedMax,bed)
    minAltitude=Math.min(minAltitude,y);highestBank=Math.max(highestBank,Math.abs(f.bank))
    const power=f.ended?0:sprayPower(y,speed,bed)
    const flow=sprayFlow(f,speed,power)
    const values=[...f.state,f.throttle,f.pitchControl.command,f.extraG,...f.w,f.speed,f.agl,
      f.bank,f.pitch,f.heading,cmd.roll,+f.gearCmd,+f.sas,power,...flow,status[f.ended]]
    check(values.length===96&&values.every(Number.isFinite),'invalid telemetry at '+i)
    word(i+1)
    for(const v of values){view.setFloat64(off,v,true);off+=8}
  }
  check(current===rows.length-1&&off===data.length,'incomplete scenario')
  return {data,statistics:{name,frames:+count,floorQueries:samples,bedMax,minAltitude,highestBank:highestBank*180/Math.PI,terminal:status[f.ended]}}
}
globalThis.captureSkyWeb=record
