import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
// Supply a repeatable animation clock. This checks control logic, not device speed.
const browser=await openBrowser()
try{
  const p=await browser.newPage({viewport:{width:852,height:393},hasTouch:true,isMobile:true,deviceScaleFactor:3})
  await p.addInitScript(()=>{
    const raf=window.requestAnimationFrame.bind(window)
    let t=0,n=0,last=-1
    window.requestAnimationFrame=fn=>raf(now=>{
      if(now!==last){
        last=now
        if(document.body?.dataset.state==='flight'){
          if(!n)t=performance.now()
          n++
          t+=n<=115?20:1000/60
        }else{t=now;n=0}
      }
      fn(t)
    })
  })
  await p.goto(pathToFileURL(process.cwd()+'/dist/index.html').href+'?bay=surf')
  await p.tap('#play')
  const width=()=>p.locator('#scene').evaluate(c=>c.width)
  const before=await width()
  await p.waitForFunction(w=>document.querySelector('#scene').width<w,before)
  const down=await width()
  await p.waitForFunction(w=>document.querySelector('#scene').width>w,down)
  const up=await width()
  console.log('50 Hz then 60 Hz, width:',before,down,up)
  assert.deepEqual([before,down,up],[1278,1175,1226])
}finally{await browser.close()}
