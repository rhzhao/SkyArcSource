// Offline presentation checks. Uses the same local Chromium helper as check-dashboard.
import { resolve } from "node:path"
import { pathToFileURL, fileURLToPath } from "node:url"
import { existsSync } from "node:fs"
import assert from "node:assert/strict"
process.chdir(fileURLToPath(new URL("..",import.meta.url)))
const web=resolve(process.env.SKYARC_WEB || "../SkyArcWeb")
const {openBrowser}=await import(pathToFileURL(resolve(web,"tests/chrome.mjs")))
const browser=await openBrowser()
try {
  for(const [width,height] of [[1480,940],[390,844]]) {
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<600})
    const errors=[]
    page.on("pageerror",e=>errors.push(String(e)))
    await page.goto(pathToFileURL(resolve("reports/093/index.html")).href)
    const data=await page.evaluate(async()=>{
      await Promise.all([...document.images].map(i=>i.decode()))
      const v=document.querySelector("video")
      v.currentTime=9
      await new Promise((ok,fail)=>{ v.onseeked=ok;v.onerror=fail;setTimeout(()=>fail("movie timeout"),5000) })
      const slider=document.querySelector("#split")
      slider.value="31"
      slider.dispatchEvent(new Event("input"))
      return {
        numbered:[...document.querySelectorAll("img, video")].map(x=>+x.src.split("/").pop().slice(0,3)),
        video:[v.videoWidth,v.videoHeight,Math.floor(v.duration)],
        links:[...document.links].map(a=>a.href),
        percentage:document.querySelector("#percent").value,
        overflow:document.documentElement.scrollWidth-innerWidth
      }
    })
    assert.deepEqual(data.numbered,[272,273,274,275,276,277,278,279])
    assert.deepEqual(data.video,[1920,1080,24])
    assert.equal(data.percentage,"31%")
    assert.equal(data.overflow,0)
    for(const href of data.links) assert.ok(existsSync(fileURLToPath(href)),href)
    assert.deepEqual(errors,[])
    console.log(width,height,"offline decode, order, stereo, links and playback passed")
    await page.close()
  }
} finally { await browser.close() }
