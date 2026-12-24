// Verify the shipped offline report in Chrome. Same dependency as the physics dashboard.
import {resolve} from 'node:path'
import {pathToFileURL,fileURLToPath} from 'node:url'
import {existsSync} from 'node:fs'
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb')
const {openBrowser}=await import(pathToFileURL(resolve(web,'tests/chrome.mjs')))
const browser=await openBrowser()
const errors=[]
try{
 for(const [width,height] of [[1440,950],[390,844]]){
   const page=await browser.newPage({viewport:{width,height},hasTouch:width<600})
   page.on('pageerror',err=>errors.push(String(err)))
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
   for(const route of ['index','compare']){
     await page.goto(pathToFileURL(resolve('reports/native/'+route+'.html')).href)
     for(const link of await page.locator('a').evaluateAll(a=>a.map(q=>q.href))){
        assert.ok(existsSync(fileURLToPath(link)),link)
     }
     const dims=await page.locator('img').evaluateAll(nodes=>nodes.map(i=>[i.naturalWidth,i.naturalHeight]))
     assert.equal(dims.length,route==='index'?6:2)
     for(const [w,h] of dims) assert.ok((w===1920 && h===1080)||(w===1680 && h===1008))
     if(route==='index'){
       const v=page.locator('video')
       await v.evaluate(async v=>{
          v.muted=true
          await v.play()
          v.currentTime=18
       })
       await page.waitForFunction(()=>{const v=document.querySelector('video');return v.currentTime>18.1&&!v.seeking},{},{timeout:7000})
       assert.deepEqual(await v.evaluate(v=>[v.duration,v.videoWidth,v.videoHeight]),[30,1920,1080])
       await v.evaluate(v=>v.pause())
     }else{
       for(const value of ['0','100','50']){
          await page.click('button[data-v="'+value+'"]')
          assert.equal(await page.locator('#pair').evaluate(n=>n.style.getPropertyValue('--cut')),value+'%')
       }
       await page.locator('#cut').press('ArrowRight')
       assert.equal(await page.locator('#cut').inputValue(),'51')
     }
     assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0)
     console.log(route,width,height,'OK')
   }
   await page.close()
 }
 assert.deepEqual(errors,[])
}finally{await browser.close()}
