import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
const base=process.env.QA_URL||pathToFileURL(resolve('dist/index.html')).href
const browser=await openBrowser()
const errors=[]
try{
 for(const mobile of [false,true]){
   const p=await browser.newPage({viewport:mobile?{width:874,height:402}:{width:1366,height:800},
     hasTouch:mobile,isMobile:mobile,reducedMotion:'reduce'})
   p.on('pageerror',e=>errors.push(e.message))
   p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,320))})
   await p.addInitScript(()=>{
     window.requestAnimationFrame=cb=>{window.nextFrame=cb;return 1}
     const timeout=window.setTimeout.bind(window)
     window.setTimeout=(fn,t,...args)=>timeout(fn,t===1850?10:t,...args)
   })
   const enter=async val=>{
     await p.goto(base+'?bay='+val)
     await p.waitForSelector('body[data-ready="1"]')
     await p.evaluate(()=>{window.now=performance.now()+50})
   }
   async function render(ticks=1){
     const row=await p.evaluate(n=>{
       const el=id=>document.getElementById(id)
       for(let j=0;j<n;j++)window.nextFrame(window.now+=1000/30)
       return [el('title').textContent,el('place').textContent,el('timer').textContent,
          document.body.dataset.state,el('scene').getContext('webgl2').getError()]
     },ticks)
     assert.deepEqual(errors,[])
     assert.equal(row[4],0)
     console.log(mobile?'touch':'desktop',...row)
     return row
   }
   const action=async id=>mobile?p.locator('#'+id).tap():p.locator('#'+id).click()
   await enter('39')
   assert.equal((await render())[0],'白帆港')
   if(mobile){
     await action('prev')
     assert.equal((await render())[0],'海湾斜拉桥')
   }else{
     await p.keyboard.press('b')
     assert.equal((await render())[0],'航站迎宾道')
   }
   await action('play')
   let row=await render(8)
   assert.equal(row[1],'机场海湾线')
   assert.equal(row[3],'flight')
   await p.keyboard.press('Tab')
   assert.ok(await p.isVisible('#area'))
   await p.keyboard.press('Escape')
   await p.close()
 }
 const p=await browser.newPage()
 await p.goto(base+'?bay=fly')
 await p.waitForSelector('body[data-ready="1"]')
 assert.equal(await p.textContent('#title'),'机场海湾线')
 await p.close()
 console.log('Bay entrance, touch controls and route map passed')
}finally{await browser.close()}
