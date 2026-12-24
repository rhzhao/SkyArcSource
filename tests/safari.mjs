import {createServer} from 'node:http'
import {readFileSync,mkdirSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {resolve} from 'node:path'
const udid=process.argv[2]
if(!udid)throw Error("Pass the UDID of a booted iPhone simulator")
mkdirSync('.build/qa',{recursive:true})
const script=`<script>
(async()=>{
 const wait=ms=>new Promise(r=>setTimeout(r,ms)), el=id=>document.getElementById(id)
 if(!document.body.dataset.ready)return
 const view=code=>{
   for(const event of ['keydown','keyup'])window.dispatchEvent(new KeyboardEvent(event,{code}))
 }
 view('KeyN')
 for(const [steps,id] of [[0,'cape'],[1,'wheel'],[1,'coaster'],[2,'orchard'],[1,'beach'],[1,'reef'],[1,'gusts'],[1,'crests'],[1,'pier'],[1,'arcade'],[1,'canopy'],[1,'piers'],[1,'cove'],[1,'glass']]){
   for(let i=0;i<steps;i++)view('ArrowRight')
   await wait(1750)
   await fetch('/'+id+'?d='+encodeURIComponent([el('title').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 view('KeyB')
 for(const [steps,id] of [[0,'terminal'],[1,'island'],[1,'cables'],[1,'quay'],[2,'ocean'],[2,'boats']]){
   for(let i=0;i<steps;i++)view('ArrowRight')
   await wait(1750)
   await fetch('/'+id+'?d='+encodeURIComponent([el('title').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 for(const [turns,id] of [[8,'bank'],[2,'town'],[3,'waves'],[1,'ridge']]){
   for(let i=0;i<turns;i++)view('ArrowLeft')
   await wait(1900)
   await fetch('/'+id+'?d='+encodeURIComponent([el('title').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 el('sights').click()
 el('play').click()
 await wait(2300)
 el('fuelSummary').click()
 document.querySelector('[data-fuel="2"]').click()
 el('autoHold').click()
 await wait(1800)
 await fetch('/systems?d='+encodeURIComponent([el('fuelAmount').textContent,el('limitRead').textContent,el('holdValue').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 el('autoHold').click()
 document.querySelector('[data-fuel="1"]').click()
 el('systemsClose').click()
 document.querySelector('[data-gear=down]').click()
 await wait(2400)
 const checks=[document.body.dataset.state,el('timer').textContent,el('gearValue').textContent]
 await fetch('/flight?d='+encodeURIComponent(checks.join(' / ')))
 el('cam').click(); el('cam').click()
 await wait(2400)
 await fetch('/instruments?d='+encodeURIComponent([document.body.className,el('scene').getContext('webgl2').getError(),document.body.dataset.trace].join(' / ')))
 const trace=async(n,label,name)=>{
   window.dispatchEvent(new KeyboardEvent('keydown',{code:'Digit'+n}))
   if(n!==5)el('cam').click()
   const until=Date.now()+30000
   // Sample deep inside the cloud, not a momentary wisp at its edge.
   // Give WebKit two actual frames to present and recheck, even at low FPS.
   const match=()=>el('flowState').textContent===label&&(n===6||n===5?
     parseFloat(el('mach').textContent.slice(2))>=.99:
     parseInt(el('timer').textContent.slice(-2),10)>=7)
   while(Date.now()<until){
     if(match()){
       await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
       if(match())break
     }
     await wait(70)
   }
   await fetch('/'+name+'?d='+encodeURIComponent([el('place').textContent,el('flowState').textContent,el('mach').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 window.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyO'}))
 await wait(2200)
 await fetch('/offshore?d='+encodeURIComponent([el('place').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 el('boost').click()
 await wait(1900)
 await fetch('/boost?d='+encodeURIComponent([el('thrust').textContent,el('boost').getAttribute('aria-pressed'),el('scene').getContext('webgl2').getError()].join(' / ')))
 el('boost').click()
 if(el('thrust').textContent!=='100%')await fetch('/boost?d=invalid-exit')
 window.dispatchEvent(new KeyboardEvent('keydown',{code:'Digit4'}))
 await wait(2200)
 await fetch('/bay?d='+encodeURIComponent([el('place').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 await trace(5,'凝结云','mist')
 const limit=Date.now()+22000
 while(Date.now()<limit&&parseFloat(el('mach').textContent.slice(2))<1.03)await wait(100)
 await fetch('/cleared?d='+encodeURIComponent([el('flowState').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 await trace(6,'凝结云','transonic')
 await trace(7,'穿云','cloud')
 const key=(code,type='keydown')=>window.dispatchEvent(new KeyboardEvent(type,{code}))
 for(const [button,axis,label] of [['KeyE','偏航','yaw'],['KeyS','俯仰','pitch']]){
   key('Digit2');key('Digit2','keyup')
   key(button)
   const until=Date.now()+40000
   while(Date.now()<until){
     const info=el('flightMode').textContent
     if(info.includes(axis)&&parseInt(info.split(' ')[1],10)>=360)break
     await wait(65)
   }
   const angle=el('flightMode').textContent
   key(button,'keyup')
   await fetch('/'+label+'?d='+encodeURIComponent([el('place').textContent,angle,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 key('Digit3');key('Digit3','keyup')
 await wait(3500)
 await fetch('/ground?d='+encodeURIComponent([el('place').textContent,el('agl').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
 for(const [code,label] of [['Digit0','emerald'],['KeyL','glacier']]){
   key(code);key(code,'keyup')
   const until=Date.now()+24000
   while(el('timer').textContent==='00:00'&&Date.now()<until)await wait(120)
   await wait(1850)
   await fetch('/'+label+'?d='+encodeURIComponent([el('place').textContent,el('agl').textContent,document.body.dataset.trace,el('scene').getContext('webgl2').getError()].join(' / ')))
 }
 view('KeyP')
 await wait(500)
 el('pick').click()
 view('KeyN')
 // Select the wave close-up, then use its flight start on touch.
 for(let i=0;i<8;i++)el('next').click()
 el('play').click()
 await wait(3400)
 await fetch('/flyby?d='+encodeURIComponent([el('place').textContent,el('agl').textContent,el('scene').getContext('webgl2').getError()].join(' / ')))
})()
</script>`
const page=readFileSync('dist/index.html','utf8').replace('</body>',()=>script+'</body>')
const timeout=setTimeout(()=>{console.log('Timed out');process.exit(1)},358000)
const names={pier:'236-safari-pier',arcade:'237-safari-arcade',canopy:'238-safari-canopy',piers:'239-safari-pilings',cove:'240-safari-cove',glass:'241-safari-glass',cape:'216-safari-headland',wheel:'217-safari-wheel',coaster:'218-safari-coaster',orchard:'219-safari-orchard',beach:'220-safari-beach',reef:'221-safari-reef',gusts:'222-safari-offshore',crests:'223-safari-crests',flyby:'224-safari-flyby',terminal:'199-safari-arrival',island:'200-safari-palm',cables:'201-safari-bridge',quay:'202-safari-marina',ocean:'203-safari-swells',boats:'204-safari-boats',systems:'190-safari-systems',bank:'182-safari-river',town:'183-safari-town',waves:'184-safari-waves',ridge:'185-safari-hills',bay:'144-safari-city',mist:'145-safari-mist',boost:'106-safari-afterburn',offshore:'107-safari-wind',flight:'13-safari-flight',instruments:'14-safari-cockpit',transonic:'35-safari-transonic',cloud:'36-safari-cloud',yaw:'42-safari-yaw',pitch:'49-safari-pitch',ground:'50-safari-ground',emerald:'73-safari-emerald',glacier:'74-safari-glacier'}
const expected={flight:/flight.*已放下/,instruments:/cockpit.* \/ 0 \/ [01]/,transonic:/凝结云.* \/ 0$/,cloud:/穿云.* \/ 0$/,yaw:/偏航 (?:3[6-9][0-9]|[4-9][0-9][0-9])° \/ 0$/}
expected.systems=/100% . 8[.]00 G . [0-9]+ KT . 0$/
expected.pier=/风帆海湾 . 0$/
expected.arcade=/潮汐市集 . 0$/
expected.canopy=/贝壳音乐台 . 0$/
expected.piers=/栈桥灯火 . 0$/
expected.cove=/鲛石潟湖 . 0$/
expected.glass=/琥珀街窗景 . 0$/
expected.cape=/海角新城 . 0$/
expected.wheel=/海岸摩天轮 . 0$/
expected.coaster=/海角乐园 . 0$/
expected.orchard=/柑橘巷 . 0$/
expected.beach=/流金沙滩 . 0$/
expected.reef=/黑礁浪花 . 0$/
expected.gusts=/远海风纹 . 0$/
expected.crests=/波峰与浪谷 . 0$/
expected.flyby=/贴海逐浪 . [1-9] . 0$/
expected.terminal=/航站迎宾道 . 0$/
expected.island=/棕榈度假岛 . 0$/
expected.cables=/海湾斜拉桥 . 0$/
expected.quay=/白帆港 . 0$/
expected.ocean=/长涌浪 . 0$/
expected.boats=/暮色码头 . 0$/
expected.bank=/河湾都会 . 0$/
expected.town=/沿岸小镇 . 0$/
expected.waves=/浪尖浮标 . 0$/
expected.ridge=/林海山脊 . 0$/
expected.bay=/海湾大桥 . 0$/
expected.mist=/掠海凝结 . 凝结云 .* . 0$/
expected.boost=/120% . true . 0$/
expected.offshore=/镜湾风场 . 0$/
expected.pitch=new RegExp(expected.yaw.source.replace('偏航','俯仰'))
expected.ground=/云杉溪谷 \/ [0-9]+ \/ 0$/
expected.emerald=/翡翠群岛 \/ [0-9]+ \/ 1 \/ 0$/
expected.glacier=/冰川蓝湖 \/ [0-9]+ \/ 1 \/ 0$/
const server=createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});res.end(page);return}
 const key=req.url.split('?')[0].slice(1)
 if(key==='cleared'){
   if(!/超音速 . 0$/.test(decodeURIComponent(req.url)))process.exitCode=1
   console.log(decodeURIComponent(req.url))
 }
 if(Object.hasOwn(names,key)){
   const final=key==='flyby'
   const file=resolve('.build/qa/'+names[key]+'.png')
   if(!expected[key].test(decodeURIComponent(req.url)))process.exitCode=1
   console.log(decodeURIComponent(req.url))
   execFileSync('xcrun',['simctl','io',udid,'screenshot',file],{stdio:'inherit'})
   if(final){clearTimeout(timeout);setTimeout(()=>{server.close();server.closeAllConnections()},500)}
 }
 res.writeHead(204);res.end()
})
server.listen(4187,'127.0.0.1',()=>execFileSync('xcrun',['simctl','openurl',udid,'http://127.0.0.1:4187/']))
