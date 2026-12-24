// Optional UI test. Reuses the Web team's installed Playwright and Chrome.
import {resolve} from 'node:path'
import {pathToFileURL,fileURLToPath} from 'node:url'
import {mkdirSync,readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
process.chdir(fileURLToPath(new URL('..',import.meta.url)))
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb')
const {openBrowser}=await import(pathToFileURL(resolve(web,'tests/chrome.mjs')))
const browser=await openBrowser()
const url=pathToFileURL(resolve('reports/index.html')).href
const data=JSON.parse(readFileSync('reports/summary.json'))
const errors=[]
mkdirSync('.local',{recursive:true})
try{
  for(const [n,width,height] of [['243',1440,1000],['244',390,844]]){
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<600})
    page.on('pageerror',err=>errors.push(String(err)))
    page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('blob:'))errors.push(r.url())})
    await page.goto(url)
    await page.waitForFunction(()=>!document.querySelector('#play').disabled)
    assert.equal(await page.locator('#fields tr').count(),100)
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
    assert.equal(overflow,0,'page wider than viewport')
    await page.locator('#play').click()
    await page.waitForFunction(()=>+document.querySelector('#seek').value>5)
    await page.locator('#play').click()
    await page.locator('#jump [data-tick="5"]').click()
    await page.locator('button[data-step="1"]').click()
    assert.equal(await page.inputValue('#seek'),'6')
    await page.locator('#plot').selectOption('-1')
    await page.locator('#jump button').last().click()
    assert.equal(+(await page.inputValue('#seek')),data.cases[0].fields[96].peak_tick)
    await page.fill('#filter','spray')
    assert.equal(await page.locator('#fields tr').count(),4)
    await page.fill('#filter','')
    await page.locator('#plot').selectOption('83')
    await page.evaluate(()=>{const s=document.getElementById('seek');s.value='2546';s.dispatchEvent(new Event('input'))})
    await page.evaluate(()=>{document.activeElement.blur();scrollTo(0,0)})
    await page.screenshot({path:'.local/'+n+'-replay.png',fullPage:false})
    for(const [i,r] of data.cases.entries()){
      await page.locator('#choose').selectOption(String(i))
      await page.waitForFunction(()=>!document.querySelector('#play').disabled)
      assert.equal(+(await page.getAttribute('#seek','max')),r.frames)
      const pair=await page.evaluate(()=>{
        const s=document.querySelector('#seek')
        s.value=s.max;s.dispatchEvent(new Event('input'))
        return [document.querySelector('#frame').textContent,document.querySelector('#mode').textContent,
          document.querySelector('#fields tr:first-child td:nth-child(3)').textContent,
          document.querySelector('#fields tr:first-child td:nth-child(4)').textContent]
      })
      assert.equal(pair[0],'#'+r.frames+' / '+r.frames)
      if(r.rust_end===1)assert.equal(pair[1],'触水')
      for(const [k,src] of ['fixtures/web','out'].entries()){
        const bin=readFileSync(src+'/'+r.name+'.bin')
        const x=bin.readDoubleLE(28+(r.frames-1)*772)
        assert.ok(Math.abs(parseFloat(pair[k+2])-x)<.001)
      }
    }
    await page.close()
    console.log(width+'x'+height,'playback, scrub, search, mobile layout and all '+data.cases.length+' scenarios passed')
  }
  assert.deepEqual(errors,[])
}finally{await browser.close()}
