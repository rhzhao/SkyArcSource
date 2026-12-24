import {fileURLToPath,pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
import {mkdirSync} from 'node:fs'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const {openBrowser}=await import(pathToFileURL(resolve(process.env.SKYARC_WEB||'../SkyArcWeb','tests/chrome.mjs')))
const browser=await openBrowser(), errors=[],url=pathToFileURL(resolve('reports/096/SkyArc-Atlas.html')).href
mkdirSync('.local/atlas',{recursive:true})
try{
 for(const [width,height] of [[1360,850],[390,844],[932,430]]){
   const phone=width!==1360
   const page=await browser.newPage({viewport:{width,height},hasTouch:phone,isMobile:phone})
   page.on('pageerror',e=>{errors.push(String(e));console.log('Error',e.message)})
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
   await page.goto(url);await page.waitForSelector('#loading',{state:'detached',timeout:10000})
   const draw=async()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))))
   const shot=async name=>{await draw();await page.screenshot({path:'.local/atlas/'+name+'.png'})}
   await draw()
   const stats=await page.evaluate(()=>[data.field.length,data.roads.length,(data.house??[]).length,Math.round(sample(...data.peak).h),sample(8920,-7930).h,sample(-6800,4340).h,sample(0,0).water,document.documentElement.scrollWidth-innerWidth])
   assert.deepEqual(stats,[2,198,0,3263,1264,738,1,0])
   console.log(width,stats,await page.evaluate(()=>[W,H,k,hits.length]))
   if(!phone)await shot('347-chart')
   if(width===390)await shot('349-phone')
   const openMenu=async()=>{if(await page.locator('#menu').isVisible()&&!await page.locator('#drawer').isVisible())await page.click('#menu')}
   for(const i of [0,1,2,3,4,5,6,7]){
      await openMenu();await page.locator('.entry').nth(i).click();await draw()
      assert.equal(await page.evaluate(()=>guide),i)
      if(i===0&&!phone)await shot('348-city')
      if(i===2&&width===390)await shot('350-south-sound')
      if(i===5&&width===932)await shot('351-lift')
      assert.ok(await page.locator('#inspect').isVisible())
      await page.locator('.x').click()
   }
   await openMenu()
   for(const f of ['roads','house','air','grid','contour','labels','boat','forest']){
     const box=page.locator('#l-'+f),before=await box.isChecked()
     await box.click();assert.notEqual(await page.evaluate(f=>flags[f],f),before)
     await box.click()
   }
   await page.selectOption('#step','50');await draw()
   assert.equal(await page.evaluate(()=>lastStep),50)
   await page.selectOption('#step','0')
   await page.click('#home');await draw()
   const rect=await page.locator('#map').boundingBox()
   const click=async(x,y)=>{if(phone)await page.touchscreen.tap(rect.x+x,rect.y+y);else await page.mouse.click(rect.x+x,rect.y+y)}
   await page.click('#measure')
   await click(rect.width*.5,rect.height*.45)
   await click(rect.width*.5,rect.height*.63)
   await draw()
   assert.ok(await page.locator('#profile').isVisible())
   assert.match(await page.locator('#inspect h3').innerText(),/180.0°/)
   if(width===1360)await shot('352-profile')
   await page.click('#again');await page.click('#measure')
   await page.click('#in');await draw();assert.ok(await page.evaluate(()=>k>minK))
   await page.click('#home')
   const near=await page.evaluate(()=>{go(1);return at(1160,6200)})
   await page.click('.x');await draw()
   await click(...near);await draw()
   assert.match(await page.locator('#inspect h3').innerText(),/机场/)
   await page.click('#help');await page.click('#done')
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0)
   if(width===390){
      const c=await page.context().newCDPSession(page)
      const pts=d=>[{x:185-d,y:515,id:1},{x:185+d,y:515,id:2}]
      const before=await page.evaluate(()=>k)
      for(const [type,touchPoints] of [['touchStart',pts(42)],['touchMove',pts(68)],['touchMove',pts(96)],['touchEnd',[]]]){
         await c.send('Input.dispatchTouchEvent',{type,touchPoints})
      }
      await draw();assert.ok(await page.evaluate(()=>k)>before*1.5)
   }
   await page.close()
 }
 assert.deepEqual(errors,[])
} finally{await browser.close()}
