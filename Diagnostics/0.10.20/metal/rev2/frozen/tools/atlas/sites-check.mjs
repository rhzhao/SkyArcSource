// Run from the engine root after exporting the survey. No writes to the plan.
import {compile} from './compile-plan.mjs'
import fs from 'node:fs'
import vm from 'node:vm'
import assert from 'node:assert/strict'

const Plan=vm.runInNewContext(fs.readFileSync('tools/atlas/plan.js','utf8')+'\nPlan')
const survey=fs.readFileSync('.local/atlas/field.bin')
const doc=JSON.parse(fs.readFileSync('fixtures/world/atlas-plan.json'))
const grid=Buffer.from(survey)
const {report,bin}=compile(doc,grid)
assert(bin.equals(fs.readFileSync('fixtures/world/plan.bin')), 'Native plan differs from editor output')
for(const [x,z,kind] of [[-6800,4340,'湖泊'],[8920,-7930,'湖泊'],[14720,-7216,'河流'],[18560,-7808,'河流'],[22640,-7808,'海洋']]){
 assert.equal(Plan.waterKind(grid,Plan.index(x,z)),kind,`water at ${x},${z}`)
}
function sites(x,z,w,d){
 const zone={...doc.zones[0],kind:'lodge',min:1,max:4,density:100,points:[[x-w,z-d],[x+w,z-d],[x+w,z+d],[x-w,z+d]]}
 return compile({...doc,zones:[zone]},Buffer.from(survey)).report.zones[0]
}
assert(sites(12100,-6880,300,220).hillside>0,'Mountain lodges were rejected')
for(const [x,z] of [[1160,6200],[860,6200],[22640,-7808],[8920,-7930]]){
 const result=sites(x,z,90,200)
 assert(result.skipped>0)
 assert.equal(result.buildings,0,`Protected site at ${x},${z}`)
}
console.log('Native plan, hillside, runways and water OK',report.buildings,report.zones.reduce((n,z)=>n+z.hillside,0))
