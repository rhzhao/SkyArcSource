// Reproducible SkyArc game scenarios, laid out by simulation time.
import {Flight,dt} from '../src/physics.js'
import {Controls,defaults} from '../src/controls.js'
import {groundSource} from '../src/ground.js'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
const {floor}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const advance=(f,n,cmd)=>{for(let i=0;i<n;i++)f.step(cmd)}
function loadCase(preset){
  const f=new Flight(floor)
  f.setFuel(preset);f.reset()
  const initial={fuelKg:f.fuelKg,mass:f.mass,limitG:f.limitG,tanks:[...f.tanks],cgZ:f.cg.z,rollInertia:f.inertia.z}
  advance(f,120,{roll:.7})
  const rollDeg=f.axisArc
  f.reset(2)
  f.setThrottle(1.2)
  let off=null
  for(let j=0;j<1800&&!f.ended;j++){
    f.step({pitch:j/120>8.6?.45:0})
    if(!f.ground&&off===null)off=f.time
    if(!f.ground&&f.agl>=3)break
  }
  return {...initial,rollDeg,off,clear3m:f.agl>=3?f.time:null,ended:f.ended}
}
function trim(assisted){
  const f=new Flight(floor,12)
  f.assisted=assisted
  advance(f,840)
  const g=[]
  for(let i=0;i<120;i++){f.step();g.push(f.load)}
  return {assisted,from:7,to:8,min:Math.min(...g),max:Math.max(...g),ended:f.ended}
}
function hold(route,wait,n){
  const f=new Flight(floor,route)
  advance(f,wait)
  f.setAuto(true)
  const useMach=f.holdMach
  const target=useMach?f.machTarget:f.casTarget
  let largest=0
  for(let i=0;i<n;i++){
    f.step()
    largest=Math.max(largest,Math.abs((useMach?f.mach:f.cas)-target))
  }
  return {unit:useMach?'Mach':'kt CAS',seconds:n*dt,target,final:useMach?f.mach:f.cas,largest,active:f.auto,ended:f.ended}
}
function trace(rate){
  const f=new Flight(floor),ctl=new Controls(defaults)
  let carry=0
  const samples=[]
  // Hold, mixed inputs, release and reverse. All rates meet at these 0.5 s boundaries.
  for(const keys of [['KeyS','ShiftLeft'],['KeyE','KeyD'],[],['KeyA','KeyW','ControlLeft']]){
    ctl.keys.clear()
    for(const k of keys)ctl.keys.add(k)
    for(let i=0;i<rate/2;i++)carry=f.frame(ctl,null,1/rate,carry)
    samples.push([...f.state,f.throttle,f.extraG])
  }
  return {rate,ticks:Math.round(f.time/dt),samples,ended:f.ended}
}
export function audit(){
  const base=trace(120)
  const clocks=[30,60,90,120,144].map(rate=>{
    const {ticks,samples,ended}=trace(rate)
    const maxDelta=Math.max(...samples.flatMap((row,i)=>row.map((n,j)=>Math.abs(n-base.samples[i][j]))))
    return {rate,ticks,maxDelta,ended}
  })
  const cruise=new Flight(floor)
  advance(cruise,7200)
  return {loadCases:[0,1,2].map(loadCase),trim:[false,true].map(trim),clocks,
    speedHold:[hold(0,0,3600),hold(5,600,1800)],
    cruise:{seconds:cruise.time,speed:cruise.speed,altitude:cruise.p.y,ended:cruise.ended}}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))
 console.log(JSON.stringify(audit(),(k,v)=>typeof v==='number'?+v.toFixed(7):v,2))

