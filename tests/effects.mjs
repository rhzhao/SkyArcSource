// Fixed camera and simulated deltas with a single synchronous readback per
// measured frame. This measures browser + GPU work and is not a display FPS.
import assert from 'node:assert/strict'
import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
const browser=await openBrowser(),errors=[]
try{
 const page=await browser.newPage({viewport:{width:1280,height:800},reducedMotion:'reduce'})
 page.on('pageerror',e=>errors.push(e.message))
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,700))})
 await page.addInitScript(()=>{window.requestAnimationFrame=f=>{window.frame=f;return 1}})
 await page.goto(pathToFileURL(resolve('dist/index.html')).href)
 const report=await page.evaluate(()=>{
   const el=name=>document.getElementById(name), canvas=el('scene')
   const gl=canvas.getContext('webgl2'),dest=new Uint8Array(4)
   const device=gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)
   const press=(code,type='keydown')=>window.dispatchEvent(new KeyboardEvent(type,{code}))
   const tap=code=>{press(code);press(code,'keyup')}
   let t=performance.now()
   const measurements=[]
   const draw=dt=>{window.frame(t+=dt)}
   el('play').click()
   for(const quality of [2,1]){
     tap('Escape');el('options').click()
     document.querySelector('[data-setting=quality][data-value="'+quality+'"]').click()
     el('ok').click()
     for(const [label,n,pre] of [['cruise',2,1],['condensation',6,4.07],['shock',6,12.3],['pull',2,.65],['cloud',7,6.15],['water',9,2.8]]){
       tap('Digit'+n);tap('KeyC')
       if(label==='pull')press('KeyS')
       t=Math.max(t,performance.now())
       for(let i=0;i<pre*20;i++)draw(50)
       const ms=[],states=new Set()
       for(let j=0;j<78;j++){
         const start=performance.now()
         draw(1000/60)
         gl.readPixels(10,10,1,1,gl.RGBA,gl.UNSIGNED_BYTE,dest)
         if(j>=6)ms.push(performance.now()-start)
         states.add(el('flowState').textContent)
       }
       if(label==='pull')press('KeyS','keyup')
       ms.sort((a,b)=>a-b)
       const metric=q=>+ms[Math.floor(q*ms.length)].toFixed(2)
       measurements.push({quality,label,size:[canvas.width,canvas.height],n:ms.length,median:metric(.5),p95:metric(.95),states:[...states],error:gl.getError()})
     }
   }
   return {device,measurements}
 })
 console.log(JSON.stringify(report,null,2))
 assert.deepEqual(errors,[])
 for(const sample of report.measurements){
   assert.equal(sample.error,0)
   const label={condensation:'凝结云',shock:'超音速',pull:'翼面凝结',cloud:'穿云'}[sample.label]
   if(label)assert.ok(sample.states.includes(label),sample.label)
 }
}finally{await browser.close()}
