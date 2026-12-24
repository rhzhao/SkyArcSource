import {openBrowser} from './chrome.mjs'
import {mkdirSync} from 'node:fs'
import assert from 'node:assert/strict'

const out=process.env.QA_OUT||'.build/qa'
mkdirSync(out,{recursive:true})
const browser=await openBrowser(),errors=[]
async function setup(mobile){
  const p=await browser.newPage({
    viewport:mobile?{width:844,height:390}:{width:1440,height:880},
    deviceScaleFactor:mobile?2:1,isMobile:mobile,hasTouch:mobile,reducedMotion:'reduce'
  })
  p.on('pageerror',e=>errors.push(e.message))
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,250))})
  await p.addInitScript(()=>{
    window.requestAnimationFrame=f=>{window.nextFrame=f;return 1}
    const schedule=window.setTimeout.bind(window)
    window.setTimeout=(fn,ms,...args)=>schedule(fn,ms===1850?5:ms,...args)
  })
  await p.goto(process.env.QA_URL||new URL('../dist/index.html',import.meta.url).href)
  await p.evaluate(()=>{
    let t=performance.now()
    window.run=n=>{
      t=Math.max(t,performance.now()+1)
      for(let i=0;i<n;i++)window.nextFrame(t+=1000/30)
    }
  })
  return p
}
async function take(p,name,frames,expected){
  await p.evaluate(n=>window.run(n),frames)
  await p.waitForTimeout(190)
  const info=await p.evaluate(()=>{
    const el=id=>document.getElementById(id)
    return {...Object.fromEntries(['place','timer','flowState','mach','thrust'].map(id=>[id,el(id).textContent])),
      boost:el('boost').getAttribute('aria-pressed'),cockpit:document.body.classList.contains('cockpit'),
      error:el('scene').getContext('webgl2').getError()}
  })
  console.log(name||'control',JSON.stringify(info))
  assert.equal(info.error,0)
  for(const [k,v] of Object.entries(expected))assert.equal(info[k],v,k)
  if(name)await p.screenshot({path:out+'/'+name+'.png'})
  return info
}
try{
  const p=await setup(false)
  await p.keyboard.press('o')
  await take(p,'101-wind-flight',30,{place:'镜湾风场',boost:'false'})
  await p.keyboard.press('z')
  await p.keyboard.press('c')
  await take(p,'102-afterburn',30,{thrust:'120%',boost:'true'})
  await p.keyboard.press('c')
  await take(p,'103-boost-panel',6,{thrust:'120%',cockpit:true})
  await p.keyboard.press('z')
  await take(p,null,7,{thrust:'100%',boost:'false'})
  await p.keyboard.press('5')
  const atMach=await take(p,'113-sea-vapour',147,{thrust:'120%',place:'掠海凝结',flowState:'凝结云',cockpit:false})
  assert.ok(Math.abs(Number(atMach.mach.slice(2))-1)<.02)
  await take(p,null,55,{flowState:'超音速'})
  await p.keyboard.press('4')
  await take(p,'151-bridge-flight',69,{place:'海湾大桥',error:0})
  await p.keyboard.press('Tab')
  await p.waitForTimeout(200)
  await p.screenshot({path:out+'/156-chart.png'})
  await p.keyboard.press('Tab')
  await p.keyboard.press('Escape')
  await p.evaluate(()=>document.getElementById('options').click())
  for(const i of [1,0,2]){
    await p.evaluate(i=>document.querySelector('[data-setting=livery][data-value="'+i+'"]').click(),i)
    assert.equal(await p.evaluate(()=>JSON.parse(localStorage.getItem('skyarc.prefs.v2')).livery),i)
  }
  await p.evaluate(()=>document.getElementById('ok').click())
  await p.keyboard.press('c')
  await take(p,'152-newlook',12,{place:'海湾大桥'})
  await p.close()
  const m=await setup(true)
  await m.keyboard.press('o')
  await m.evaluate(()=>window.run(15))
  async function touch(id,fraction=.5){
    const {x,y,width,height}=await m.locator('#'+id).boundingBox()
    await m.touchscreen.tap(x+width*.5,y+height*fraction)
  }
  await touch('touchPower',1/6)
  await take(m,'104-touch-dry',8,{thrust:'100%',boost:'false'})
  await touch('touchPower',.012)
  const top=await take(m,null,8,{boost:'true'})
  assert.ok(parseInt(top.thrust)>=117)
  await touch('boost')
  await take(m,null,8,{thrust:'100%',boost:'false'})
  await touch('boost')
  await take(m,'105-touch-afterburn',23,{thrust:'120%',boost:'true'})
  assert.deepEqual(errors,[])
}finally{await browser.close()}
