import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const b=await openBrowser()
try{
 const p=await b.newPage({viewport:{width:852,height:393},deviceScaleFactor:3,isMobile:true,hasTouch:true})
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const url=pathToFileURL(process.cwd()+'/dist/index.html').href+'?bay=surf'
 await p.goto(url)
 const size=()=>p.locator('#scene').evaluate(c=>[c.width,c.height])
 assert.deepEqual(await size(),[1278,589])
 await p.tap('#settings')
 await p.tap('[data-setting=monitor][data-value="1"]')
 await p.tap('#ok')
 await p.tap('#play')
 await p.waitForFunction(()=>document.querySelector('#perfMeter').textContent.includes('P95'))
 console.log('auto',await p.innerText('#perfMeter'))
 await p.tap('#pause')
 await p.tap('#pick')
 await p.tap('#settings')
 await p.tap('[data-setting=quality][data-value="2"]')
 assert.deepEqual(await size(),[1704,786])
 await p.tap('#ok')
 await p.reload()
 assert.deepEqual(await size(),[1704,786])
 await p.tap('#play')
 await p.waitForFunction(()=>document.querySelector('#perfMeter').textContent.includes('P95'))
 console.log('ultra',await p.innerText('#perfMeter'))
 assert.deepEqual(errors,[])
}finally{await b.close()}
