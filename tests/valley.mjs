// Compare forest instances using each version's actual terrain, with the
// same seed, units and slope baseline. No imported street tree arrays.
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
async function survey(root){
  const file=p=>pathToFileURL(resolve(root,p))
  const {plant}=await import(file('src/conifers.js'))
  const {groundSource}=await import(file('src/ground.js'))
  const {ground}=groundSource(readFileSync(file('assets/terrain.bin')))
  let slopes=0,upperBand=0,valley=0
  for(const {list:a} of plant(ground,random))for(let k=0;k<a.length;k+=8){
    const x=a[k],y=a[k+1],z=a[k+2]
    if(y>=300&&Math.hypot(ground(x+5,z)-ground(x-5,z),ground(x,z+5)-ground(x,z-5))>1)slopes++
    if(y>=900&&y<1200)upperBand++
    if((x-5210)**2+(z-4140)**2<90000)valley++
  }
  return {version:JSON.parse(readFileSync(file('package.json'))).version,slopes,upperBand,valley}
}
const before=process.argv[2]?await survey(process.argv[2]):null,after=await survey(process.cwd())
console.log(JSON.stringify({before,after},null,2))
if(before)assert.ok(after.slopes>before.slopes*2)
