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
   await enter('53')
   for(const label of ['风帆海湾', '潮汐市集', '贝壳音乐台', '栈桥灯火', '鲛石潟湖', '琥珀街窗景']){
     assert.equal((await render(3))[0],label)
     await action('next')
   }
   await enter('surf')
   assert.equal((await render())[0],'贴海逐浪')
   await action('play')
   const row=await render(45)
   assert.equal(row[1],'贴海逐浪')
   assert.equal(row[3],'flight')
   await p.keyboard.press('Tab')
   assert.ok(await p.isVisible('#area'))
   await p.close()
 }
 const page=await browser.newPage()
 const expected=["225-fan","226-roll","227-cove","228-arcade","229-canopy","230-pilings","231-lagoon","232-direct","233-bounce","234-glass"]
 await page.goto(pathToFileURL(resolve('docs/Breakers.html')).href)
 for(const [width,height] of [[1366,768],[393,850],[852,393]]){
   await page.setViewportSize({width,height})
   const data=await page.evaluate(()=>[document.documentElement.scrollWidth,Array.from(document.querySelectorAll('article')).map(a=>[a.querySelector('b').textContent,a.querySelector('h2 a').search,a.querySelector('img').getAttribute('src').split('/').pop(),a.querySelector('img').naturalWidth,a.querySelector('img').naturalHeight])])
   assert.equal(data[0],width)
   assert.deepEqual(data[1],expected.map((id,i)=>[id.slice(0,3),'?bay='+(i<2?'surf':Math.min(i+51,58)),id+'.png',1680,1008]))
   for(let i=0;i<3;i++){
     await page.locator('#light button').nth(i).click()
     assert.equal(await page.locator('#light article:visible b').textContent(),String(232+i))
   }
   console.log(width,data[1].length,'captures')
 }
 const vid=await page.evaluate(async()=>{
   const v=document.querySelector('video')
   if(!v.readyState)await new Promise(r=>v.onloadedmetadata=r)
   const result=[v.videoWidth,v.videoHeight,v.duration]
   for(const t of [.3,2.61,5.7,8.43,10.59,14.73]){
     await new Promise((resolve,reject)=>{v.onerror=reject;v.onseeked=resolve;v.currentTime=t})
     if(v.error||v.readyState<2)throw Error('Video error')
   }
   return result
 })
 console.log('Film',...vid)
 assert.deepEqual(vid,[1440,864,15])
 await page.locator('article h2 a').first().click()
 await page.waitForSelector('body[data-ready="1"]')
 assert.equal(await page.textContent('#title'),'贴海逐浪')
 console.log('Offline selection and video OK')
} finally {await browser.close()}