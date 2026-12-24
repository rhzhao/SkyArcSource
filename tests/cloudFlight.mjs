import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
// Diagnostic hooks are compiled only into the temporary test page.
const src=readFileSync('src/main.js','utf8')+`
window.stats=()=>({time:f.time,contact:world.cloudContact,segments:world.volume.trail.count.value,
  history:cloudPass.u.history.value,buffer:[cloudPass.back.width,cloudPass.back.height],
  size:[canvas.width,canvas.height],mist:light.u.uMist.value,gl:renderer.getContext().getError()})
`
const js=(await build({stdin:{contents:src,resolveDir:resolve('src')},bundle:true,format:'iife',write:false,minify:true,loader:{'.bin':'binary','.mesh':'binary'}})).outputFiles[0].text
const dir='.build/qa076'
mkdirSync(dir,{recursive:true})
writeFileSync(dir+'/cloud.html',readFileSync('src/shell.html','utf8').replace('/* CSS */',()=>readFileSync('src/style.css','utf8')).replace('/* JS */',()=>js))
const b=await openBrowser()
try{
 for(const phone of [false,true]){
  const p=await b.newPage({viewport:phone?{width:852,height:393}:{width:1100,height:620},deviceScaleFactor:phone?3:1,hasTouch:phone,isMobile:phone})
  const errors=[]
  p.on('pageerror',e=>errors.push(String(e)))
  p.on('console',m=>{if(m.type()==='error'){if(!errors.length)console.log(m.text().slice(0,1600));errors.push(m.text().slice(0,100))}})
  await p.goto(pathToFileURL(resolve(dir+'/cloud.html')).href+'?bay=cloud')
  await p.click('#play')
  const samples=[]
  for(const t of [2,5,6.3,7,8,9,10.5,12]){
   await p.waitForFunction(t=>window.stats().time>=t,t,{timeout:22000})
   const v=await p.evaluate(()=>window.stats())
   samples.push(v)
   console.log(phone?'phone':'mac',JSON.stringify(v))
   if(!phone&&[2,7,10.5].includes(t))await p.screenshot({path:dir+'/'+({2:'245-entry',7:'246-core',10.5:'247-exit'})[t]+'.png'})
  }
  assert.deepEqual(errors,[])
  assert.ok(samples.every(v=>!v.gl&&v.size.every((n,i)=>Math.ceil(n/2)===v.buffer[i])))
  assert.ok(samples.some(v=>v.history>0&&v.segments>0&&v.contact>.1))
  assert.equal(samples.at(-1).segments,0)
  await p.close()
 }
}finally{await b.close()}
