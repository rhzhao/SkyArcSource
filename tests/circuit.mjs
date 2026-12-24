import {openBrowser} from './chrome.mjs'
import {mkdirSync} from 'node:fs'
import assert from 'node:assert/strict'

const browser=await openBrowser(),errors=[]
mkdirSync('.build/qa',{recursive:true})
try{
 const p=await browser.newPage({viewport:{width:1392,height:846},reducedMotion:'reduce'})
 p.on('pageerror',e=>errors.push(e.stack))
 p.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().slice(0,2500))})
 p.on('crash',()=>errors.push('Browser tab crashed'))
 await p.addInitScript(()=>{
   window.requestAnimationFrame=f=>{window.drawNow=f;return 1}
 })
 await p.goto(new URL('../dist/index.html',import.meta.url).href,{timeout:75000})
 assert.deepEqual(errors,[])
 await p.evaluate(()=>{
   const el=id=>document.getElementById(id)
   let time=performance.now()
   window.next=(n=1)=>{
     time=Math.max(performance.now(),time)
     for(let i=0;i<n;i++)window.drawNow(time+=1000/25)
     return [el('title').textContent,el('scene').getContext('webgl2').getError(),document.body.dataset.state]
   }
 })
 const shot=async(name)=>{
   const dat=await p.evaluate(()=>next(2))
   console.log(name||'-',...dat)
   assert.equal(dat[1],0)
   if(name)await p.screenshot({path:'.build/qa/'+name+'.png'})
   assert.deepEqual(errors,[])
 }
 await shot(null)
 await p.evaluate(()=>document.querySelector('#sights').click())
 for(let i=0;i<await p.evaluate(()=>parseInt(document.getElementById('total').innerText.split('/')[1]));i++){
   await shot(({18:'154-spring',22:'155-runway',25:'153-glacier'})[i]||['75-terminal-close',null,'76-city-dusk',null,null,null,null,'109-runway-night','79-village','77-evergreen-close','78-shore-close',null,null,null,null,null,null,null,null,'108-docks'][i])
   await p.keyboard.press('ArrowRight')
 }
 await p.keyboard.press('Escape')
 assert.equal(await p.locator('#title').innerText(),'雪岭海湾')
 await p.keyboard.press('p')
 await p.evaluate(()=>document.querySelector('#play').click())
 assert.equal(await p.locator('#place').innerText(),'海岛机场')
 await p.keyboard.press('c')
 await p.keyboard.press('c')
 await shot(null)
 for(const [k,name,title] of [['0','71-emerald-flight','翡翠群岛'],['l','72-glacier-flight','冰川蓝湖']]){
   await p.keyboard.press(k)
   await p.evaluate(()=>next(54))
   await shot(name)
   assert.equal(await p.locator('#place').innerText(),title)
   assert.equal(await p.isVisible('#scrim'),false)
 }
 assert.deepEqual(errors,[])
 console.log('Circuit passed')
}finally{await browser.close()}
