import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
console.log("start");const browser=await openBrowser();console.log("browser")
try{
const [w,h]=[+(process.argv[2]||1440),+(process.argv[3]||860)]
const page=await browser.newPage({viewport:{width:w,height:h}})
page.on('console',m=>console.log(m.text().slice(0,2000)))
page.on('pageerror',e=>console.log(e.stack.slice(0,1000)))
console.log("loading");await page.goto("http://127.0.0.1:4173/",{timeout:10000});console.log("loaded")
await page.waitForTimeout(750);console.log('shooting')
await page.screenshot({path:'.build/01-home.png'})
}finally{await browser.close()}
