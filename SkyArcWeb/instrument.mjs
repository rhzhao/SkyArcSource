import {openBrowser} from '../tests/chrome.mjs'
import {pathToFileURL} from 'node:url'
const b=await openBrowser()
try{
 const page=await b.newPage({viewport:{width:1380,height:800}})
 page.on('console',msg=>console.log(msg.text().slice(0,200)))
 await page.goto(pathToFileURL('dist/index.html').href)
 await page.click('#play')
 await page.keyboard.press('c')
 await page.waitForTimeout(2150)
 await page.screenshot({path:'.build/03-cockpit.png'})
}finally{await b.close()}
