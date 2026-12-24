import {openBrowser} from './chrome.mjs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import {mkdirSync} from 'node:fs'
import assert from 'node:assert/strict'
const out=process.env.QA_OUT||'.build/qa'
mkdirSync(out,{recursive:true})
const url=process.env.QA_URL||pathToFileURL(resolve('dist/index.html')).href
const browser=await openBrowser()
const errors=[]
try{
 const p=await browser.newPage({viewport:{width:1360,height:820},reducedMotion:'reduce'})
 p.on('pageerror',e=>{console.error(e);errors.push(e.message)})
 p.on('console',m=>{if(m.type()==='error'){console.error(m.text().slice(0,1500));errors.push(m.text())}})
 await p.addInitScript(()=>{
   window.requestAnimationFrame=f=>{window.nextFrame=f;return 1}
   // Avoid a help toast over the image when accelerating the game clock.
   const schedule=window.setTimeout.bind(window)
   window.setTimeout=(fn,ms,...args)=>schedule(fn,ms===1850?5:ms,...args)
 })
 await p.goto(url)
 await p.evaluate(()=>{
   const el=id=>document.getElementById(id)
   el('settings').click();document.querySelector('[data-setting=quality][data-value="2"]').click();el('ok').click()
   el('play').click()
   const dispatch=(code,t)=>window.dispatchEvent(new KeyboardEvent(t,{code}))
   window.down=key=>dispatch(key,'keydown')
   window.up=key=>dispatch(key,'keyup')
   window.tap=key=>{down(key);up(key)}
   window.zoom=deltaY=>el('scene').dispatchEvent(new WheelEvent('wheel',{deltaY}))
   let t=performance.now()+1
   window.run=(sec)=>{
     const n=Math.round(30*sec)
     for(let i=0;i<n;i++)nextFrame(t+=1000/30)
   }
   window.start=(n,orbit=true)=>{
     tap('Digit'+n)
     if(orbit)tap('KeyC')
     t=Math.max(t,performance.now()+2)
     nextFrame(t)
   }
 })
 const report=[]
 const capture=async(name,action)=>{
   await p.evaluate(action)
   await p.waitForTimeout(350)
   await p.screenshot({path:out+'/'+name+'.png'})
   const item=await p.evaluate(()=>Object.fromEntries(['place','mach','gforce','flowState','flightMode','heading','timer','vs','agl','alerts','gearValue','thrust'].map(k=>[k,document.getElementById(k).textContent])))
   console.log(name,JSON.stringify(item))
   report.push(item)
   const gl=await p.evaluate(()=>document.getElementById('scene').getContext('webgl2').getError())
   assert.equal(gl,0)
   assert.equal(await p.isVisible('#scrim'),false)
 }
 await capture('23-transonic',()=>{start(6);zoom(185);run(4.3)})
 await capture('24-shock',()=>run(9.5))
 await capture('25-pull',()=>{start(2);run(1);down('KeyS');run(1.2);up('KeyS')})
 await capture('26-cloud',()=>{start(7);zoom(542);run(7)})
 await capture('27-water',()=>{start(9);run(3.25)})
 await capture('28-loop',()=>{start(2);down('KeyS');run(2.65);up('KeyS')})
 await capture('29-roll',()=>{start(2);down('KeyD');run(1.04);up('KeyD')})
 await capture('30-yaw',()=>{start(2);down('KeyE');run(3.35);up('KeyE')})
 await capture('31-approach',()=>{start(8,false);run(2.45)})
 await capture('32-rollout',()=>{run(.5);down('KeyS');run(.1);up('KeyS');run(1.8);down('ControlLeft');down('Space');run(2.1);up('ControlLeft');up('Space')})
 await capture('33-takeoff',()=>{start(1);down('ShiftLeft');run(9.0);up('ShiftLeft');down('KeyS');run(.52);up('KeyS');run(1.5)})
 await capture('37-default-pitch',()=>{start(2);down('KeyS');run(7.05);up('KeyS')})
 await capture('38-default-roll',()=>{start(2);down('KeyD');run(2.2);up('KeyD')})
 await capture('39-default-yaw',()=>{start(2);down('KeyE');run(8.45);up('KeyE')})
 for(const [i,name] of ['俯仰','滚转','偏航'].entries()){
   const label=report[11+i].flightMode
   assert.ok(label.startsWith(name)&&parseInt(label.split(' ')[1],10)>=360,label)
 }
 assert.equal(report[0].flowState,'凝结云')
 assert.equal(report[1].flowState,'超音速')
 assert.equal(report[2].flowState,'翼面凝结')
 assert.equal(report[3].flowState,'穿云')
 for(const [i,name] of ['俯仰','滚转','偏航'].entries()){
   const r=report[5+i]
   assert.ok(r.flightMode.startsWith(name)&&parseInt(r.flightMode.split(' ')[1],10)>90,r.flightMode)
 }
 assert.match(report[9].alerts,/已接地/)
 assert.ok(Number(report[10].agl)>5)
 assert.deepEqual(errors,[])
 console.log('Manoeuvres passed')
}finally{await browser.close()}
