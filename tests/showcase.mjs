import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'

const browser=await openBrowser(),errors=[]
const page=new URL('../docs/Showcase.html',import.meta.url)
const manifest=JSON.parse(readFileSync(new URL('v0.6.0/screens.json',page)))
try{
  assert.equal(manifest.length,43)
  for(const [i,r] of manifest.entries()){
    assert.equal(+r.id,114+i)
    assert.ok(r.file.split('/').at(-1).startsWith(r.id+'-'))
    assert.equal(createHash('sha256').update(readFileSync(new URL(r.file,page))).digest('hex'),r.sha256)
  }
  for(const width of [1440,375]){
    const p=await browser.newPage({viewport:{width,height:860},reducedMotion:'reduce',hasTouch:width<600})
    p.on('pageerror',e=>errors.push(e.message))
    p.on('requestfailed',r=>{if(!r.url().endsWith('.mp4'))errors.push(r.url())})
    await p.goto(page.href)
    const media=await p.evaluate(async()=>{
      const imgs=Array.from(document.images)
      const links=Array.from(document.querySelectorAll('#gallery a'))
      for(const img of imgs){img.loading='eager';await img.decode()}
      if(imgs.length!==42||links.length!==43)throw Error('missing files')
      const cuts=Array.from(document.querySelectorAll('article'))
      if(cuts.length!==13)throw Error('pair count')
      for(const pair of cuts){
        const slider=pair.querySelector('.wipe')
        for(const [n,b] of [...pair.querySelectorAll('button')].entries()){
          b.click()
          if(b.getAttribute('aria-pressed')!=='true'||+slider.value!==[100,50,0][n])throw Error(pair.id)
        }
        slider.value=34
        slider.dispatchEvent(new Event('input'))
        if(pair.querySelector('.compare').style.getPropertyValue('--cut')!=='34%')throw Error(pair.id)
        slider.dispatchEvent(new MouseEvent('dblclick'))
      }
      if(document.documentElement.scrollWidth>innerWidth)throw Error('horizontal overflow')
      return [...document.querySelectorAll('#gallery img, #gallery video')].map((el,i)=>{
        const id=String(i+114)
        if(!links[i].textContent.startsWith(id)||el.src!==links[i].href||!(el.alt||'146').startsWith(id))throw Error(id)
        return el.src.split('/').at(-1)
      })
    })
    assert.deepEqual(media,manifest.map(r=>r.file.split('/').at(-1)))
    await p.locator('#city .wipe').press('ArrowRight')
    assert.equal(await p.locator('#city .wipe').inputValue(),'51')
    await p.locator('#film button[data-rate="4"]').click()
    await p.waitForFunction(()=>document.querySelector('video').currentTime>.1)
    const test=await p.evaluate(async()=>{
      const v=document.querySelector('video')
      v.pause()
      const timestamps=[]
      for(const t of [.3,3.63,5.2,9]){
        const presented=new Promise(ok=>v.requestVideoFrameCallback((_,m)=>ok(m.mediaTime)))
        v.currentTime=t
        timestamps.push(await presented)
      }
      return {rate:v.playbackRate,duration:v.duration,w:v.videoWidth,h:v.videoHeight,timestamps}
    })
    assert.ok(test.timestamps.every((v,i)=>Math.abs(v-[.3,3.63,5.2,9][i])<.05))
    assert.equal(test.rate,4)
    assert.equal(test.w,1440)
    assert.equal(test.h,864)
    assert.ok(Math.abs(test.duration-10)<.05)
    console.log(width,'px · 13 sliders · 42 PNG · video decode, time and speed checks passed',JSON.stringify(test))
    await p.close()
  }
  assert.deepEqual(errors,[])
}finally{await browser.close()}
