import {chromium} from 'playwright'
import {existsSync} from 'node:fs'
export const openBrowser=()=>chromium.launch({
  headless:true,
  executablePath:process.env.CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/usr/bin/google-chrome','/usr/bin/chromium'].find(existsSync),
  args:['--enable-webgl','--ignore-gpu-blocklist','--use-angle=metal','--enable-unsafe-swiftshader']
})
if(process.argv[1].endsWith('chrome.mjs')){
 const browser=await openBrowser()
 const page=await browser.newPage()
 console.log(await page.evaluate(()=>{const gl=document.createElement('canvas').getContext('webgl2'); return gl?.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)}))
 await browser.close()
}
