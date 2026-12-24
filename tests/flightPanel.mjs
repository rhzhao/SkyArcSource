import {openBrowser} from './chrome.mjs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {mkdirSync} from 'node:fs'
import assert from 'node:assert/strict'
const browser=await openBrowser(),out=process.env.QA_OUT||'.build/panel'
mkdirSync(out,{recursive:true})
const url=process.env.QA_URL||pathToFileURL(resolve('dist/index.html')).href
const errors=[]
async function draw(p,n){
  await p.evaluate(n=>window.run(n),n)
  await p.waitForTimeout(110)
}
async function image(p,name){
  const item=await p.evaluate(()=>{
    const $=id=>document.getElementById(id)
    const box=$('systems'),r=box.getBoundingClientRect()
    return {error:$('scene').getContext('webgl2').getError(),overflow:box.scrollWidth>box.clientWidth+1,
      fits:r.x>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,
      ...Object.fromEntries(['massRead','fuelRead','limitRead','holdValue','cas','systemsMode','thrust','timer','nativeRead'].map(v=>[v,$(v).textContent]))}
  })
  console.log(name,item)
  assert.equal(item.error,0)
  assert.ok(item.fits&&!item.overflow)
  await p.screenshot({path:out+'/'+name+'.png'})
  return item
}
async function create(width,height,phone=false){
  const p=await browser.newPage({viewport:{width,height},hasTouch:phone,isMobile:phone,reducedMotion:'reduce'})
  p.on('pageerror',e=>errors.push(e.message))
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,150))})
  await p.addInitScript(()=>{
    window.requestAnimationFrame=f=>{window.nextFrame=f;return 1}
    const schedule=window.setTimeout.bind(window)
    window.setTimeout=(fn,ms,...args)=>schedule(fn,ms===1850?8:ms,...args)
  })
  await p.goto(url)
  await p.evaluate(()=>{
    document.getElementById('play').click()
    let t=performance.now()
    window.run=n=>{
      t=Math.max(performance.now()+2,t)
      for(let i=0;i<n;i++)window.nextFrame(t+=1000/30)
    }
  })
  await draw(p,3)
  return p
}
// No access to private game state. Inspect only the game UI and WebGL error flag.
const click=(p,selector)=>p.locator(selector).evaluate(e=>e.click())
const pressed=(p)=>p.getAttribute('#autoHold','aria-pressed')
try{
  const p=await create(1440,880)
  const key=k=>p.keyboard.press(k)
  await key('i')
  assert.equal(await p.textContent('#fuelAmount'),'55%')
  await key('u');await draw(p,3)
  assert.equal(await p.textContent('#limitRead'),'8.00 G')
  await key('u');await draw(p,4)
  assert.equal(await p.textContent('#fuelAmount'),'25%')
  await key('r');await draw(p,2)
  assert.equal(await p.textContent('#fuelAmount'),'25%')
  await key('u');await key('i');await key('t');await draw(p,82)
  assert.equal(await pressed(p),'true')
  const a=await image(p,'186-cruise')
  assert.match(a.holdValue,/KT/)
  await p.keyboard.down('Shift');await draw(p,3);await p.keyboard.up('Shift')
  assert.equal(await pressed(p),'false')
  await key('i');await key('c');await key('c');await draw(p,14)
  assert.ok(await p.isVisible('body.cockpit'))
  await image(p,'187-cockpit')
  await key('6');await draw(p,150);await key('t');await draw(p,4)
  assert.match(await p.textContent('#holdValue'),/^M /)
  await key('z');await draw(p,2)
  assert.equal(await pressed(p),'false')
  await key('1');await key('t');await draw(p,3)
  assert.equal(await pressed(p),'false')
  await key('2');await key('Escape');await click(p,'#options')
  await click(p,'[data-tab="0"]');await click(p,'[data-setting="airTemp"][data-value="2"]')
  await click(p,'[data-tab="1"]');await click(p,'[data-setting="raw"][data-value="1"]')
  await click(p,'#ok');await key('i');await draw(p,3)
  assert.equal(await p.textContent('#systemsMode'),'原始解算')
  assert.equal(await p.textContent('#airRead'),'ISA +20 °C')
  assert.ok(parseInt(await p.textContent('#cas'))<485)
  await p.close()
  const m=await create(874,402,true)
  const tap=async selector=>{
    const b=await m.locator(selector).boundingBox()
    await m.touchscreen.tap(b.x+b.width/2,b.y+b.height/2);await draw(m,3)
  }
  await tap('#fuelSummary');await tap('[data-fuel="2"]')
  assert.equal(await m.textContent('#fuelAmount'),'100%')
  await tap('#autoHold')
  assert.equal(await pressed(m),'true')
  await draw(m,31)
  await image(m,'188-touch')
  await tap('#systemsClose');await tap('#touchPower')
  assert.equal(await pressed(m),'false')
  await m.setViewportSize({width:390,height:844})
  await draw(m,3)
  await tap('#fuelSummary')
  await tap('[data-fuel="0"]')
  assert.equal(await m.textContent('#fuelAmount'),'25%')
  await image(m,'189-portrait')
  await m.close()
  assert.deepEqual(errors,[])
  console.log('Flight panel passed')
}finally{await browser.close()}
