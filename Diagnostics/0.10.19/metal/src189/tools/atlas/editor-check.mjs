import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import {readFileSync,mkdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {compile} from './compile-plan.mjs'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
mkdirSync('.local/terrain98',{recursive:true})
import assert from 'node:assert/strict'
const {openBrowser}=await import(pathToFileURL(resolve(process.env.SKYARC_WEB||'../SkyArcWeb','tests/chrome.mjs')))
const b=await openBrowser()
const url=process.env.EDIT_URL||pathToFileURL(resolve('reports/096/SkyArc-Editor.html')).href
let errors=[]
async function page(mobile=false){
 const p=await b.newPage({viewport:mobile?{width:390,height:844}:{width:1400,height:920},isMobile:mobile,hasTouch:mobile,acceptDownloads:true})
 p.setDefaultTimeout(6500)
 p.on('pageerror',e=>{errors.push(e);console.log(e.stack)})
 p.on('console',m=>{if(m.type()==='error')console.log(m.text())})
 await p.goto(url,{timeout:18000})
 await p.waitForSelector('#loading',{state:'detached',timeout:12500})
 return p
}
const snap=async(p,name)=>{await p.waitForTimeout(330);await p.screenshot({path:'.local/terrain98/'+name+'.png'})}
const screen=(p,pt)=>p.evaluate(q=>{
 const r=el.getBoundingClientRect(),[x,y]=at(...q);return [x+r.x,y+r.y]
},pt)
const count=p=>p.locator('#counts').textContent()
const dot=async(p,pt)=>p.mouse.click(...await screen(p,pt))
async function stroke(p,from,to){
 await p.mouse.move(...await screen(p,from));await p.mouse.down()
 await p.mouse.move(...await screen(p,to),{steps:7});await p.mouse.up()
}
async function polygon(p,pts){
 for(const pt of pts)await dot(p,pt)
 await p.click('#finishZone')
}
async function download(p,name){
 const ready=p.waitForEvent('download')
 await p.click('#savePlan')
 const d=await ready,file='.local/terrain98/'+name+'.json'
 await d.saveAs(file);return JSON.parse(readFileSync(file,'utf8'))
}
try{
 const p=await page()
 // Verify the published zoning layer before working in a clean test draft.
 const initial=await download(p,'current-map')
 assert.deepEqual(initial.zones,JSON.parse(readFileSync('fixtures/world/atlas-plan.json')).zones)
 await p.click('#clearPlan');await p.click('#dlgYes')
 await snap(p,'623-desktop')
 const m=await page(true)
 await m.click('#clearPlan');await m.click('#dlgYes')
 await snap(m,'624-mobile')
 assert.equal(await m.evaluate(()=>document.body.scrollWidth),390)
 assert.equal(await p.locator('#kinds button').count(),10)
 assert.equal(await p.evaluate(()=>editing),true)
 await p.click('[data-site="7"]');await p.click('[data-brush="ridge"]')
 const peak=()=>p.evaluate(()=>Plan.bed(grid,Plan.index(...data.peak)))
 const start=await peak()
 await stroke(p,[-7120,-3856],[-6870,-3720])
 console.log('Relief',start,await peak(),await count(p))
 assert.ok(await peak()>start)
 await p.click('#undoPlan');assert.equal(await peak(),start)
 await p.click('#redoPlan');assert.ok(await peak()>start)
 await p.click('#comparePlan');assert.equal(await peak(),start)
 await p.click('#comparePlan');assert.ok(await peak()>start)
 await p.click('[data-site="1"]')
 const txt=await count(p)
 await dot(p,[1160,6200]);assert.equal(await count(p),txt)
 await p.click('[data-site="4"]');await p.click('[data-brush="level"]')
 await p.fill('#altitude','752');await p.locator('#altitude').blur()
 await dot(p,[-6800,4340])
 assert.deepEqual(await p.evaluate(()=>[wet(Plan.index(-6800,4340)),Plan.baseOf(grid,Plan.index(-6800,4340))]),[0,752])
 await p.click('#undoPlan')
 assert.equal(await p.evaluate(()=>wet(Plan.index(-6800,4340))),2)
 // The former 1.1 km eastern collar is editable. Verify a real exported
 // stroke there and a relative-water stroke in the descending gorge.
 await p.click('[data-site="6"]')
 const collar=[10800,-6800]
 const atBed=pt=>p.evaluate(q=>{const i=Plan.index(...q);return [Plan.fixed(grid,i),Plan.baseOf(grid,i),Plan.level(grid,i),wet(i)]},pt)
 const beforeCollar=await atBed(collar)
 assert.equal(beforeCollar[0],false)
 await p.click('[data-brush="raise"]');await dot(p,collar)
 assert.ok((await atBed(collar))[1]>beforeCollar[1])
 const patch=await download(p,'east-collar')
 assert.ok(compile(patch,readFileSync('.local/atlas/field.bin')).report.edited>0)
 await p.click('#undoPlan');assert.deepEqual(await atBed(collar),beforeCollar)
 await p.click('[data-site="8"]');await p.click('[data-brush="level"]')
 await p.check('#relativeWater')
 await p.fill('#altitude','-8');await p.locator('#altitude').blur()
 await dot(p,[11264,-7392])
 for(const pt of [[11232,-7392],[11264,-7392],[11296,-7392]]){
  const [locked,bed,stage,water]=await atBed(pt)
  assert.equal(locked,false);assert.equal(stage-bed,8);assert.equal(water,2)
 }
 await p.click('#undoPlan')
 console.log('Eastern lake collar and variable river level verified')
 await p.click('#zoneMode');await p.click('#growthSite')
 await p.click('[data-kind="apartments"]')
 await p.fill('#zoneName','城北公寓');await p.locator('#zoneName').blur()
 await polygon(p,[[2050,-5380],[2550,-5450],[2680,-5150],[2430,-4860],[2140,-4920]])
 console.log('Zoning',await count(p))
 assert.match(await p.innerText('#zoneSummary'),/[1-9]\d* 栋/)
 await stroke(p,[2050,-5380],[1980,-5410])
 await p.fill('#highFloor','18');await p.locator('#highFloor').blur()
 await p.click('#newZone');await p.click('[data-kind="retail"]')
 await polygon(p,[[1330,-4610],[1620,-4890],[1880,-4720],[1790,-4460],[1510,-4320],[1240,-4410]])
 await p.click('#newZone');await p.click('[data-kind="park"]')
 await polygon(p,[[2310,-5260],[2460,-5280],[2500,-5170],[2350,-5120]])
 await p.click('[data-zone="0"]');await p.click('#growthSite')
 await snap(p,'625-zones')
 const doc=await download(p,'sample')
 assert.equal(doc.zones.length,3)
 assert.equal(doc.zones[0].max,18)
 assert.equal(doc.zones[0].name,'城北公寓')
 assert.ok(Math.abs(doc.zones[0].points[0][0]-1980)<5)
 assert.ok(doc.heights.length)
 const g=()=>readFileSync('.local/atlas/field.bin')
 const {bin,report}=compile(doc,g())
 assert.ok(report.buildings>10)
 assert.equal(bin.length,16+report.edited*8+report.buildings*28)
 assert.match(await count(p),new RegExp(report.buildings+' 栋'))
 for(const bad of [{base:'wrong'},{zones:[{...doc.zones[0],points:[[0,0],[90,90],[0,90],[90,0]]}]},{heights:[[0,0,4000]]}])assert.throws(()=>compile({...doc,...bad},g()))
 const counts=await count(p)
 await p.reload();await p.waitForSelector('#loading',{state:'detached',timeout:15000})
 assert.equal(await count(p),counts)
 await p.click('#clearPlan');await p.click('#dlgYes')
 assert.match(await count(p),/0 个高程点/)
 await p.setInputFiles('#importFile','.local/terrain98/sample.json')
 await p.waitForFunction(()=>document.getElementById('counts').textContent.includes('3 个分区'))
 assert.equal(await count(p),counts)
 assert.deepEqual(await download(p,'roundtrip'),doc)
 console.log('Round trip',counts)
 await m.tap('[data-brush="raise"]')
 const c=await m.context().newCDPSession(m)
 const pts=d=>[{x:180-d,y:280,id:1},{x:180+d,y:280,id:2}]
 const before=await m.evaluate(()=>k)
 for(const [type,touchPoints] of [['touchStart',pts(42)],['touchMove',pts(68)],['touchMove',pts(96)],['touchEnd',[]]]){
  await c.send('Input.dispatchTouchEvent',{type,touchPoints})
 }
 assert.ok(await m.evaluate(()=>k)>before*1.5)
 assert.match(await count(m),/^0 个高程点/)
 await m.tap('#zoneMode');await m.tap('#growthSite')
 await m.waitForTimeout(250)
 for(const pt of [[2120,-5350],[2590,-5330],[2500,-4900],[2070,-4900]])await m.touchscreen.tap(...await screen(m,pt))
 await m.tap('#finishZone')
 console.log('Touch',await count(m))
 assert.match(await count(m),/1 个分区/)
 await m.setViewportSize({width:932,height:430})
 await m.waitForTimeout(120)
 assert.equal(await m.evaluate(()=>document.body.scrollWidth),932)
 assert.deepEqual(errors,[])
}finally{await b.close()}
