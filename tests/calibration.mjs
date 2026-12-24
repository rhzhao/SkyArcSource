import {Flight,dt} from '../src/physics.js'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'

export const speeds=[60,80,100,120,140,165,200,230,250,275,300,330,360,400,450,500]
export const sticks=[-1,-.75,-.5,-.25,0,.25,.5,.75,1]
const round=x=>Math.round(x*1000)/1000

// No key ramp or terrain input. Start all nine flights with identical trim,
// fuel/power, density, level attitude and TAS. Subtract the unforced trajectory.
export function measure(height,tas,inputs=sticks){
  const f=new Flight(()=>0)
  const raw=inputs.map(pitch=>{
    f.reset()
    f.api.reset(0,height,0,0,tas/f.api.soundSpeed(height),0)
    f.read()
    for(let i=0;i<120;i++)f.step({pitch})
    if(f.ended)throw Error(f.ended)
    return f.pitch*180/Math.PI
  })
  const neutral=raw[inputs.indexOf(0)]
  return {height,tas,eas:round(tas*Math.sqrt(f.api.density(height)/1.225)),
    neutral:round(neutral),degrees:raw.map(a=>round(a-neutral))}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const rows=[500,1940,7800].flatMap(h=>speeds.map(v=>measure(h,v)))
  console.log(JSON.stringify({units:'m, m/s, degrees relative to neutral',seconds:120*dt,sticks,rows},null,2))
}
