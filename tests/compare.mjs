import {openBrowser} from './chrome.mjs'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const browser=await openBrowser()
const messages=[]
const expected=JSON.parse(readFileSync('docs/v0.3.2/calibration.json')).rows
try{
  for(const width of [1440,375]){
    const page=await browser.newPage({viewport:{width,height:860}})
    page.on('pageerror',e=>messages.push(e.message))
    await page.goto(new URL('../docs/Compare.html',import.meta.url).href)
    assert.equal(await page.innerText('#new'),'+53.8°')
    assert.equal(await page.innerText('#old'),'+43.6°')
    assert.equal(await page.locator('#chart circle').count(),32)
    const measured=await page.evaluate(()=>{
      const values=[]
      for(const opt of document.querySelectorAll('#height option')){
        opt.selected=true
        for(const ctrl of document.querySelectorAll('#stick option')){
          ctrl.selected=true
          ctrl.parentElement.dispatchEvent(new Event('input'))
          values.push([...document.querySelectorAll('#rows tr')].map(r=>parseFloat(r.cells[2].textContent)))
        }
      }
      return values
    })
    for(let i=0;i<measured.length;i++){
      const start=Math.floor(i/9)*16
      const values=expected.slice(start,start+16).map(r=>Number(r.degrees[i%9].toFixed(1)))
      assert.deepEqual(measured[i],values)
    }
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    for(const w of await page.locator('.wipe').all()){
      await w.scrollIntoViewIfNeeded()
      await w.fill('72')
      assert.ok(await w.evaluate(async e=>{
        const photos=e.parentElement.querySelectorAll('img')
        await Promise.all([...photos].map(p=>p.decode()))
        return [...photos].every(p=>p.naturalWidth===1440&&p.naturalHeight===864)&&e.parentElement.style.getPropertyValue('--split')==='72%'
      }))
    }
    console.log('width',width,'px, 432 data points, 3 image pairs OK')
    await page.close()
  }
  assert.deepEqual(messages,[])
}finally{await browser.close()}
