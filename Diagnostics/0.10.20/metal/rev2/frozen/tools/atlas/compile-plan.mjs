// Convert a reviewed editor export into native records. Never change the
// active world unless the caller explicitly requests --apply.
import fs from 'node:fs'
import {resolve,dirname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import vm from 'node:vm'
const root=resolve(dirname(fileURLToPath(import.meta.url)),'../..')
const Plan=vm.runInNewContext(fs.readFileSync(resolve(root,'tools/atlas/plan.js'),'utf8')+'\nPlan')
Plan.loadDistrict(fs.readFileSync(resolve(root,'graphics/assets/district.mask')),Plan.streets(fs.readFileSync(resolve(root,'fixtures/world/peninsula.txt'),'utf8')),JSON.parse(fs.readFileSync(resolve(root,'graphics/assets/quay.json'),'utf8')))
const river=fs.readFileSync(resolve(root,'fixtures/world/eastern-river.bin'))
Plan.loadStages(Uint16Array.from({length:river.length/4},(_,i)=>river.readUInt16LE(i*4+2)))
export function compile(json,grid){
 const base=createHash('sha256').update(grid).digest('hex')
 if(grid.length!==4*Plan.N**2)throw Error('Expected a 3073 × 3073 survey')
 const {edits,zones,name}=Plan.validate(json,base,grid)
 for(const [id,h] of edits)Plan.set(grid,id,h)
 const {result,status,total}=Plan.generate(grid,zones)
 const bin=Buffer.alloc(16+edits.size*8+total*28)
 bin.write('SKYPLAN1');bin.writeUInt32LE(edits.size,8);bin.writeUInt32LE(total,12)
 let i=16
 for(const [id,h] of edits){bin.writeUInt32LE(id,i);bin.writeUInt32LE(h,i+4);i+=8}
 for(const group of result)for(const o of group){
   for(const v of [o.x,o.z,o.w,o.d,o.yaw]){bin.writeFloatLE(v,i);i+=4}
   bin.writeUInt32LE(o.floors,i);bin.writeUInt32LE(o.kind,i+4);i+=8
 }
 return {bin,report:{name,base,edited:edits.size,buildings:total,zones:zones.map((z,i)=>({...z,areaM2:Plan.area(z.points),buildings:result[i].length,...status[i]}))}}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [file,mode]=process.argv.slice(2)
 if(!file||mode&&mode!=='--apply')throw Error('node tools/atlas/compile-plan.mjs <plan.json> [--apply]')
 if(fs.statSync(file).size>16*1024**2)throw Error('Plan exceeds 16 MiB')
 const {bin,report}=compile(JSON.parse(fs.readFileSync(file,'utf8')),fs.readFileSync(resolve(root,'.local/atlas/field.bin')))
 const draft=resolve(root,'.local/atlas'),dest=resolve(root,'fixtures/world/plan.bin')
 fs.writeFileSync(resolve(draft,'plan-review.json'),JSON.stringify(report,null,2))
 fs.writeFileSync(resolve(draft,'plan-preview.bin'),bin)
 if(mode==='--apply'){
  const stamp=new Date().toISOString().replace(/:/g,'-')
  fs.copyFileSync(dest,resolve(draft,'plan-before-'+stamp+'.bin'))
  fs.writeFileSync(dest+'.tmp',bin)
  fs.renameSync(dest+'.tmp',dest)
 }
 console.log(JSON.stringify({applied:mode==='--apply',changes:report.edited,buildings:report.buildings,zones:report.zones.length,report:resolve(draft,'plan-review.json')}))
}
