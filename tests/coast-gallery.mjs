import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'

const browser=await openBrowser(),errors=[]
try{
  for(const width of [1440,375]){
    const p=await browser.newPage({viewport:{width,height:836},reducedMotion:'reduce',hasTouch:width<600})
    p.on('pageerror',e=>errors.push(e.message))
    p.on('requestfailed',r=>errors.push(r.url()))
    await p.goto(new URL('../docs/Coast.html',import.meta.url).href)
    const data=await p.evaluate(async()=>{
      const images=Array.from(document.querySelectorAll('#gallery img'))
      await Promise.all(images.map(img=>{img.loading='eager';return img.decode()}))
      const extra=[...document.querySelectorAll('#flight a')]
      if(extra.length!==13)throw Error('missing flight photos')
      for(const [i,a] of extra.entries()){
        const im=a.querySelector('img')
        im.loading='eager'
        await im.decode()
        const id=String(i+101)
        if(im.src!==a.href||!im.alt.startsWith(id)||!a.textContent.startsWith(id)||!im.src.includes('/'+id+'-'))throw Error(im.src)
      }
      const links=[...document.querySelectorAll('.links a')]
      const pairs=[...document.querySelectorAll('article')]
      for(const pair of pairs){
        const div=pair.querySelector('.compare'),knob=pair.querySelector('.wipe')
        for(const [i,button] of [...pair.querySelectorAll('button')].entries()){
          button.click()
          if(button.getAttribute('aria-pressed')!=='true'||[100,50,0][i]!==+knob.value)throw Error(pair.id)
        }
        knob.value=34
        knob.dispatchEvent(new Event('input'))
        if(div.style.getPropertyValue('--cut')!=='34%')throw Error(pair.id)
        knob.dispatchEvent(new MouseEvent('dblclick'))
        if(+knob.value!==50)throw Error(pair.id)
      }
      return {count:pairs.length,overflow:document.documentElement.scrollWidth-innerWidth,
        ids:images.map((img,i)=>{
          if(img.naturalWidth!==1680||img.naturalHeight!==1008||links[i].href!==img.src)throw Error(img.src)
          if(!img.alt.startsWith(String(i+81))||!links[i].textContent.startsWith(String(i+81)))throw Error(img.alt)
          return img.src.split('/').at(-1).split('-')[0]
        })}
    })
    assert.equal(data.overflow,0)
    assert.equal(data.count,10)
    assert.deepEqual(data.ids,Array.from({length:20},(_,i)=>String(i+81)))
    const handle=p.locator('#coast .wipe')
    await handle.scrollIntoViewIfNeeded()
    await handle.press('ArrowRight')
    assert.equal(await handle.inputValue(),'51')
    await p.close()
    console.log(width,'px, 33 images in order, matching links, 10 working sliders')
  }
  assert.deepEqual(errors,[])
}finally{await browser.close()}
