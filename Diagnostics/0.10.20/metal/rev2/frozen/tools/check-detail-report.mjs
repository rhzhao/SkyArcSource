// The album is self-contained. Exercise both mouse and narrow touch layouts offline.
import { resolve } from "node:path"
import { pathToFileURL, fileURLToPath } from "node:url"
import { existsSync,readFileSync } from "node:fs"
import assert from "node:assert/strict"
process.chdir(fileURLToPath(new URL("..",import.meta.url)))
const web=resolve(process.env.SKYARC_WEB || "../SkyArcWeb")
const {openBrowser}=await import(pathToFileURL(resolve(web,"tests/chrome.mjs")))
const base=resolve("reports/094")
const rows=readFileSync(resolve(base,"frames.csv"),"utf8").trim().split("\n").slice(1).map(x=>x.split(","))
const results=JSON.parse(readFileSync(resolve(base,"timings.json"),"utf8"))
assert.equal(rows.length,5760)
for(const [width,items] of Object.entries(results)){
  for(const [scene,values] of Object.entries(items)){
    for (const release of ["before","after"]){
      const times=rows.filter(r=>r[0]===width && r[2]===release && (r[3]===scene || scene==="combined")).map(r=>+r[6]).sort((a,b)=>a-b)
      assert.equal(times.length,scene==="combined"?1440:288)
      assert.deepEqual(values[release],[.50,.95].map(p=>times[Math.ceil(times.length*p)-1]))
    }
  }
}
const browser=await openBrowser()
try {
  for(const [width,height] of [[1480,940],[390,844]]){
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<600})
    const errors=[]
    page.on("pageerror",e=>errors.push(String(e)))
    await page.goto(pathToFileURL(resolve(base,"index.html")).href)
    const album=await page.evaluate(async()=>{
      const numbered=Array.from(document.querySelectorAll("#routes img,#grid img"),img=>+img.src.split("/").pop().slice(0,3))
      const input=document.getElementById("split")
      input.value="66"
      input.dispatchEvent(new Event("input"))
      const pos=getComputedStyle(document.querySelector("#stage")).getPropertyValue("--pos")
      const shots=[]
      for(const b of document.querySelectorAll("#routes button")){
        b.click()
        await Promise.all([...document.images].map(i=>i.decode()))
        shots.push(...[...document.querySelectorAll("#stage img")].map(x=>[+x.src.split("/").pop().slice(0,3),x.naturalWidth]))
      }
      const links=Array.from(document.links,a=>a.href)
      const read=()=>[...document.querySelectorAll("tbody tr:first-child td")].slice(1).map(td=>td.textContent)
      const full=read()
      document.getElementById("phone").click()
      return {numbered,shots,pos,links,full,phone:read(),overflow:document.documentElement.scrollWidth-innerWidth}
    })
    assert.deepEqual(album.numbered,Array.from({length:11},(_,i)=>280+i))
    assert.deepEqual(album.shots,Array.from({length:10},(_,i)=>[280+Math.floor(i/2),1920]))
    assert.equal(album.pos.trim(),"66%")
    for(const [tab,px] of [["full",1920],["phone",1536]]) {
      const m=results[px].combined
      assert.deepEqual(album[tab],[m.before[0],m.after[0],m.before[1],m.after[1]].map(n=>(n/1000).toFixed(2)))
    }
    for(const href of album.links)assert.ok(existsSync(fileURLToPath(href)),href)
    assert.equal(album.overflow,0)
    assert.deepEqual(errors,[])
    console.log(width,"px: all 11 views, 5 wipe controls, both timing tables, 5760 samples and local links passed")
    await page.close()
  }
}finally{await browser.close()}
