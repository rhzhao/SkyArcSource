// Use the same Playwright install as the reference replay. No network access.
import { resolve } from 'node:path'
import { fileURLToPath,pathToFileURL } from 'node:url'
import { existsSync } from 'node:fs'
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb')
const {openBrowser}=await import(pathToFileURL(resolve(web,'tests/chrome.mjs')))
const browser=await openBrowser()
try {
  for (const [width,height] of [[1440,920],[390,844]]) {
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<600})
    const errors=[]
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('request',r=>{if (!r.url().startsWith('file:'))errors.push(r.url())})
    await page.goto(pathToFileURL(resolve('reports/092/index.html')).href)
    const shots=await page.locator('figure').evaluateAll(nodes=>nodes.map(n=>{
      const image=n.querySelector('img')
      return [n.querySelector('.number').textContent,(image||n.querySelector('video')).getAttribute('src'),image?.naturalWidth||0,image?.naturalHeight||0]
    }))
    assert.equal(shots.length,11)
    shots.forEach(([id,path,w,h],i)=>{
      assert.equal(id,String(i+261))
      assert.ok(path.startsWith(id+'-'))
      if(i<6)assert.deepEqual([w,h],[1920,1080])
      if(i>=6&&i<10)assert.ok(w>h&&h>950)
      if(i==10)assert.equal(path,'271-Arc07.mp4')
    })
    for (const link of await page.locator('a').evaluateAll(a=>a.map(q=>q.href))) {
      const url=new URL(link)
      assert.ok(existsSync(fileURLToPath(url)),link)
      if (url.hash)assert.ok(await page.locator(url.hash).count(),link)
    }
    await page.waitForFunction(()=>document.querySelector('video').readyState>=1)
    const info=await page.evaluate(async()=>{
      const v=document.querySelector('video')
      v.muted=true
      v.currentTime=20
      await v.play()
      v.pause()
      return [v.videoWidth,v.videoHeight,v.duration,document.documentElement.scrollWidth]
    })
    assert.deepEqual(info,[1920,1080,30,width])
    assert.equal(await page.locator('polyline').count(),2)
    const seek=page.locator('#clock')
    await seek.fill('251')
    assert.match(await page.locator('#sample').innerText(),/1[.]00/)
    await seek.fill('530')
    assert.match(await page.locator('#sample').innerText(),/0[.]000/)
    assert.deepEqual(errors,[])
    console.log(width+'x'+height+' gallery sequence, local links, no overflow, graph & movie seek passed')
    await page.close()
  }
} finally { await browser.close() }
