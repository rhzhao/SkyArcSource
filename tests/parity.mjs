import {pilotCommand} from '../src/power.js'
import {execFileSync} from 'node:child_process'
import {mkdirSync,readdirSync} from 'node:fs'
import assert from 'node:assert/strict'
import {Flight,routes,fuelPresets} from '../src/physics.js'
const dir=process.env.AGY_CORE||'core'
mkdirSync('.build',{recursive:true})
const files=readdirSync(dir+'/src').filter(n=>n.endsWith('.c')).map(n=>dir+'/src/'+n)
execFileSync('cc',['-O2','-std=c17','-I'+dir+'/include',...files,'tests/native.c','-o','.build/native'],{stdio:'inherit'})
const tests=[
 ['pitch',0,8,(t)=>({pitch:t<1?.58:t<2?-.44:0})],
 ['roll',0,6,(t)=>({roll:t<2.45?.78:t<3.3?-.25:0})],
 ['yaw',0,6,(t)=>({yaw:t<2?-.76:t<4?.62:0})],
 ['direct',0,4,t=>({pitch:.22*Math.sin(3*t),roll:.3*Math.cos(t),yaw:.08})],
 ['takeoff',2,14,t=>({throttle:Math.min(1.2,t*.45),pitch:t>8.9&&t<9.95?.43:0,gear:t<11})],
 ['landing',7,14,t=>({throttle:t<5?.12:0,wheelBrake:t>=5})],
 ['transonic',5,9,t=>({})],
 ['light roll',0,5,t=>({roll:t<1?.64:0}),0],
 ['heavy roll',0,5,t=>({roll:t<1?.64:0}),2],
 ['warm',0,8,t=>({}),1,20],
 ['cold',0,8,t=>({}),1,-15],
 ['hold CAS',0,16,t=>({hold:t===0})],
 ['hold Mach',5,15,t=>({hold:t===5})],
 ['low altitude',12,8,t=>({})]
]
const report=[]
// Same state and pilot commands, no SkyArc outer-stick or trim assistance.
// Tolerances in the field units, including N, kg/s, m, kg·m².
const limits={cas:.1,n1:.04,n2:.04,egt:1,mass:.05,fuelKg:.05,flow:.02,limitG:.001,
 netThrust:55,grossThrust:55,ramDrag:55,specificPower:.15,groundFactor:.002,pla:.002,cgZ:.00005,rollInertia:.5}
for(const [name,idx,secs,input,preset=1,temp=0] of tests){
 const route=routes[idx],f=new Flight(()=>24,idx)
 f.assisted=false;f.fuelPreset=preset;f.temperature=temp;f.reset(idx)
 if(name==='direct')f.sas=false
 const count=secs*120
 let stdin=[...route.at,-route.yaw*180/Math.PI,route.speed,+!route.speed,count,fuelPresets[preset],temp].join(' ')+'\n'
 const frames=[]
 for(let i=0;i<count;i++){
  const c=input(i/120)
  if(c.hold)assert.ok(f.setAuto(true))
  if('gear'in c)f.setGear(c.gear?'down':'up')
  if('throttle'in c)f.throttle=c.throttle
  stdin+=[c.pitch||0,c.roll||0,c.yaw||0,pilotCommand(f.throttle),+!!c.airbrake,+!!c.wheelBrake,+f.gearCmd,+f.sas,+!!c.hold].join(' ')+'\n'
  f.step(c)
  assert.equal(f.ended,'',name+' step '+i)
  frames.push([...f.p,...f.v,...f.w,...f.q,f.gear,f.stickPitch,f.stickRoll,f.mach,f.load,+f.ground,
    f.cas,f.n1,f.n2,f.egt,f.mass,f.fuelKg,f.flow,f.limitG,f.netThrust,f.grossThrust,f.ramDrag,
    f.specificPower,f.groundFactor,f.pla,f.cg.z,f.inertia.z])
 }
 const native=execFileSync('.build/native',[],{input:stdin,encoding:'utf8',maxBuffer:8000000}).trim().split('\n')
 assert.equal(native.length,count)
 const metrics=Object.fromEntries(Object.keys(limits).map(k=>[k,0]))
 let pos=0,vel=0,omega=0,angle=0,actuator=0,mach=0,g=0,wheels=0
 for(let i=0;i<count;i++){
  const ref=native[i].split(' ').map(Number),sample=frames[i],d=(j)=>Math.abs(ref[j]-sample[j])
  assert.equal(ref.length,sample.length)
  Object.keys(limits).forEach((k,j)=>{metrics[k]=Math.max(metrics[k],d(19+j))})
  const length=(j)=>Math.hypot(d(j),d(j+1),d(j+2))
  pos=Math.max(pos,length(0));vel=Math.max(vel,length(3));omega=Math.max(omega,length(6))
  angle=Math.max(angle,4*Math.asin(Math.min(1,Math.hypot(length(9),d(12))/2))*180/Math.PI)
  actuator=Math.max(actuator,d(13),d(14),d(15));mach=Math.max(mach,d(16));g=Math.max(g,d(17));wheels+=d(18)
 }
 report.push({name,count,pos,vel,omega,angle,actuator,mach,g,wheels,...metrics})
}
console.log(JSON.stringify(report,null,2))
for(const r of report){
 for(const [k,bound] of Object.entries(limits))assert.ok(r[k]<bound,r.name+' '+k+' '+r[k])
 assert.ok(r.pos<.2&&r.vel<.08&&r.omega<.01&&r.angle<.08&&r.mach<.0005&&r.actuator<.01&&r.g<.08&&r.wheels===0,r.name)
}
