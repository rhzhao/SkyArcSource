import {resolve} from "node:path"
import {pathToFileURL,fileURLToPath} from "node:url"
import {readFileSync,existsSync} from "node:fs"
import {createHash} from "node:crypto"
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL("..",import.meta.url)))
const {openBrowser}=await import(pathToFileURL(resolve(process.env.SKYARC_WEB||"../SkyArcWeb",'tests/chrome.mjs')))
const url=pathToFileURL(resolve('reports/095/index.html')).href
const shots=readFileSync("reports/095/data/images.csv","utf8").trim().split(/\r?\n/).slice(1).map(row=>row.split(','))
assert.equal(shots.length,44)
for(const [f,, ,sha] of shots)assert.equal(createHash('sha256').update(readFileSync("reports/095/"+f)).digest('hex'),sha)
// Recompute the table from the archived window intervals. The first row has
// no preceding present. The simulator callback clock is a separate metric.
const data=file=>readFileSync(resolve('reports/095/data',file),'utf8')
const legacy=JSON.parse(data('legacy.json'))
assert.equal(legacy.cases.length,14)
assert.ok(legacy.cases.every(c=>c.passed && c.failed_steps===0))
assert.equal(legacy.cases.reduce((sum,c)=>sum+c.frames,0),22657)
const groups=JSON.parse(data('timings.json'))
assert.equal(groups.length,5)
const paired=groups.map(({before:a,after:b,duo})=>{
  assert.equal(a.samples,b.samples)
  const pair=k=>a[k].toFixed(3)+' → '+b[k].toFixed(3)
  return [String(a.samples),pair('p95_ms'),pair('worst_scene_p95_ms'),duo.callback_hz.toFixed(2),String(duo.samples)]
})
const windowRows=['','repeat-','third-'].map(prefix=>{
  const frames=data(prefix+'present.csv').trim().split(/\r?\n/).slice(1).map(row=>row.split(',').map(Number))
  assert.equal(frames[0][2],0)
  assert.equal(frames.at(-1)[1],3600)
  frames.forEach(([n,t,interval,...phases],i)=>{
    assert.equal(n,i+1)
    if(i){
      assert.ok(t>=frames[i-1][1] && interval>0)
      assert.ok(Math.abs(interval-phases.reduce((x,y)=>x+y))<6)
    }
  })
  const ns=frames.slice(1).map(row=>row[2]).sort((a,b)=>a-b)
  const fps=ns.length*1e9/ns.reduce((x,y)=>x+y)
  const pct=p=>(ns[Math.ceil(ns.length*p/100)-1]/1e6).toFixed(3)
  return [fps.toFixed(2),pct(95),pct(99),pct(100),String(ns.filter(x=>x*60>1e9).length)]
})
const b=await openBrowser()
const errors=[]
try{
 for(const [width,height] of [[1440,920],[390,844]]){
  const p=await b.newPage({viewport:{width,height},hasTouch:width<600})
  p.on('pageerror',err=>errors.push(String(err)))
  p.on('requestfailed',r=>errors.push(r.url()))
  await p.goto(url)
  for(const [section,expected] of [['timing',windowRows],['log',paired]]){
    const values=await p.locator('#'+section+' tbody tr').evaluateAll(rows=>
      rows.map(row=>Array.from(row.cells).slice(1).map(td=>td.textContent)))
    assert.deepEqual(values,expected)
  }
  const links=await p.evaluate(()=>[...document.links].map(a=>a.href))
  for(const l of links){const link=new URL(l);assert.ok(existsSync(fileURLToPath(link)),l);if(link.hash)assert.equal(await p.locator(link.hash).count(),1)}
  assert.equal(await p.locator('#shots figure:visible').count(),44)
  if(width>600){
    const images=await p.evaluate(async()=>{
      let out=[]
      for(const img of document.images){img.loading='eager';await img.decode();const fig=img.closest('figure'),cap=fig.querySelector('figcaption')
        out.push([img.getAttribute('src'),img.naturalWidth,img.naturalHeight,img.getAttribute('width'),img.getAttribute('height'),fig.querySelector('a').getAttribute('href'),cap.querySelector('b').textContent,cap.childNodes[1].textContent,img.alt])
      }
      return out
    })
    let n=0
    for(const [i,[f,w,h]] of shots.entries()){
      const num=f.split('-')[0],title=images[i][7]
      assert.ok(+num>n);n=+num
      assert.deepEqual(images[i],[f,Number(w),Number(h),w,h,f,num,title,num+' · '+title])
    }
  }
  let result={}
  for(const v of ['北湾','城市','机场','山海','飞行','Duo','全部']){
    await p.getByRole('button',{name:v,exact:true}).click()
    const visible=await p.locator('#shots figure:visible').count()
    result[v]=visible
    assert.ok(visible>0)
    assert.equal(await p.locator('#total').textContent(),visible+' 张原图')
    assert.equal(await p.locator('#filters [aria-pressed=true]').textContent(),v)
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0)
  }
  assert.equal(result.Duo,7);assert.equal(result.全部,44)
  assert.equal(Object.values(result).reduce((a,b)=>a+b),88)
  for(const id of ['timing','log','checks','flights']){await p.locator('nav a[href="#'+id+'"]').click();assert.equal(new URL(p.url()).hash,'#'+id)}
  await p.evaluate(()=>document.querySelectorAll('details').forEach(e=>e.open=true))
  assert.equal(await p.locator('details li:visible').count(),20)
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0)
  console.log({width,height,links:links.length,groups:result})
  await p.close()
 }
 assert.deepEqual(errors,[])
}finally{await b.close()}
