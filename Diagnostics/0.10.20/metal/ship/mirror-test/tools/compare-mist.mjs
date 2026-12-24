// Feed identical fixed-tick inputs into the original Web effect functions.
// No copied implementation and no graphics dependency in the player.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'
const src=resolve(process.env.SKYARC_WEB||'../SkyArcWeb','src')
const {flowState}=await import(pathToFileURL(resolve(src,'vapour.js')))
const {MistPulse}=await import(pathToFileURL(resolve(src,'mistPulse.js')))
const rows=readFileSync(process.argv[2],'utf8').trim().split('\n').slice(1)
const counts={}
let pulse,prev
const errors={wing:0,strength:0,shed:0,breakup:0}
for (const row of rows) {
    const [route,tick,x,y,z,speed,mach,aoa,slip,load,cloud,wing,strength,shed,breakup,sequence]=row.split(',').map(Number)
    if(prev!==route){pulse=new MistPulse();prev=route;counts[route]=0}
    assert.equal(++counts[route],tick)
    const f={time:tick/120,p:{x,y,z},speed,mach,aoa,slip,load,ground:false}
    const flow=flowState(f,1,cloud)
    pulse.update(f,flow)
    assert.equal(pulse.sequence,sequence,`event mismatch in ${route} at ${tick}`)
    const native={wing,strength,shed,breakup}
    const web={wing:flow.wing,strength:pulse.strength,shed:pulse.shed,breakup:pulse.breakup}
    for(const key in errors)errors[key]=Math.max(errors[key],Math.abs(native[key]-web[key]))
}
assert.deepEqual(counts,{10:4800,11:1440,12:1080})
console.log(JSON.stringify({samples:rows.length,counts,maximumAbsoluteError:errors},null,2))
for (const k in errors)assert.ok(errors[k]<0.0001,`${k} outside float tolerance`)
