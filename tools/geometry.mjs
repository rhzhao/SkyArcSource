// Visual reference only. Read the actual exported mesh, in the same coordinates as model.js.
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const arc=readFileSync(new URL('../assets/arc.mesh',import.meta.url))
const count=arc.readUInt32LE(),triangles=arc.readUInt32LE(4)/3
const vertices=Array.from({length:count},(_,i)=>[0,4,8].map(j=>arc.readFloatLE(8+i*32+j)*(j===8?-1:1)))
const round=n=>+n.toFixed(4)
const bounds=[0,1,2].map(i=>[Math.min(...vertices.map(p=>p[i])),Math.max(...vertices.map(p=>p[i]))].map(round))
const sizes=bounds.map(([a,b])=>round(b-a))
const plan=[[1.04,.14,-4.3],[7.98,-.18,1.67],[7.38,-.25,3.49],[1.33,.02,4.52]]
const anchors=plan.map(([a,b,c])=>{
 const d=([x,y,z])=>Math.hypot(x-a,y-b,z-c)
 const p=vertices.reduce((best,v)=>d(v)<d(best)?v:best)
 const mirror=vertices.some(([x,y,z])=>Math.hypot(x+p[0],y-p[1],z-p[2])<.005)
 assert.ok(d(p)<.02&&mirror,'wing shape changed, revisit effect attachment points')
 return {centre:[a,b,c],nearest:p.map(round),offset:round(d(p)),mirror}
})
const [inside,outside]=plan
let projected=0
for(const [i,[x,,z]] of plan.entries()){
 const [nextX,,nextZ]=plan[(i+1)%plan.length]
 projected+=x*nextZ-z*nextX
}
const sweepDeg=Math.atan2(outside[2]-inside[2],outside[0]-inside[0])*180/Math.PI
console.log(JSON.stringify({count,triangles,bounds,sizes,anchors,sweepDeg:round(sweepDeg),wingSpan:2*outside[0],bothOuterWingsApproxM2:round(Math.abs(projected))},null,2))
