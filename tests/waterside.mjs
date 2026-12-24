import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {openBrowser} from './chrome.mjs'
const root=new URL('../docs/',import.meta.url)
const records=JSON.parse(readFileSync(new URL('v0.7.0/screens.json',root)))
assert.equal(records.length,29)
for(const [i,r] of records.entries()){
  assert.equal(r.id,String(157+i))
  assert.equal(r.id,r.file.split('/').at(-1).split('-')[0])
  assert.equal(createHash('sha256').update(readFileSync(new URL(r.file,root))).digest('hex'),r.sha256)
}
const browser=await openBrowser()
try{
  for(const width of [1440,375]){
    const page=await browser.newPage({viewport:{width,height:870}})
    const errors=[]
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('requestfailed',r=>{if(!r.url().endsWith('.mp4'))errors.push(r.url())})
    await page.goto(new URL('Waterside.html',root).href)
    const res=await page.evaluate(async()=>{
      const seen=[]
      const read=async img=>{
        img.loading='eager';await img.decode()
        if(img.naturalWidth!==+img.getAttribute('width')||img.naturalHeight!==+img.getAttribute('height'))throw Error('dimension')
        if(!img.alt.startsWith(img.src.split('/').at(-1).split('-')[0]))throw Error('label')
        seen.push(img.src.split('/').at(-1))
      }
      for(const b of document.querySelectorAll('#pairs button')){
        b.click()
        await read(document.querySelector('#a'));await read(document.querySelector('#b'))
        for(const v of document.querySelectorAll('#controls button')){
          v.click()
          if(document.querySelector('input').value!==v.dataset.v)throw Error('wipe')
        }
      }
      for(const img of document.querySelectorAll('.grid img'))await read(img)
      const v=document.querySelector('video')
      if(!v.readyState)await new Promise(resolve=>v.addEventListener('loadedmetadata',resolve,{once:true}))
      for(const [i,b] of [...document.querySelectorAll('#seeks button')].entries()){
        b.click()
        if(v.seeking)await new Promise(resolve=>v.addEventListener('seeked',resolve,{once:true}))
        v.pause()
        if(Math.abs(v.currentTime-4*i)>.5)throw Error('movie position')
      }
      return {seen,overflow:document.documentElement.scrollWidth>innerWidth,video:[v.videoWidth,v.videoHeight,v.duration]}
    })
    assert.equal(res.overflow,false)
    assert.deepEqual(res.video,[1440,864,24])
    assert.deepEqual(res.seen,records.filter(r=>r.id!=='177').map(r=>r.file.split('/').at(-1)))
    await page.locator('input').press('ArrowRight')
    assert.equal(await page.locator('input').inputValue(),'1')
    assert.deepEqual(errors,[])
    console.log(width+'px, 6 pairs, 28 PNG, 6 video chapters, 29 SHA-256 values passed')
    await page.close()
  }
}finally{await browser.close()}
