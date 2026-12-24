import {openBrowser} from '../tests/chrome.mjs'
import {pathToFileURL} from 'node:url'
import {mkdirSync} from 'node:fs'
const b=await openBrowser()
const path='.build/check'
mkdirSync(path,{recursive:true})
try{
 const page=await b.newPage({viewport:{width:1060,height:644}})
 page.setDefaultTimeout(8000)
 page.on('console',msg=>console.log(msg.text().slice(0,1300)))
 page.on('pageerror',e=>console.log('ERR',e.message.slice(0,320)))
 await page.goto(pathToFileURL('dist/index.html').href)
 async function shot(id,delay=310){
   await page.waitForTimeout(delay)
   await page.screenshot({path:path+'/'+id+'.png'})
 }
 await shot('01-home')
 await page.click('#play')
 await shot('02-flight',2150)
 await page.keyboard.press('c')
 await page.keyboard.press('c')
 await shot('03-cockpit',2200)
 await page.keyboard.press('Escape')
 await page.click('#pick')
 await page.click('#prev')
 await shot('18-forest')
 await page.click('#play')
 await shot('20-forest-flight',2120)
 console.log(await page.evaluate(()=>[document.body.dataset.trace,document.getElementById('scene').getContext('webgl2').getError()]))
}finally{await b.close()}
