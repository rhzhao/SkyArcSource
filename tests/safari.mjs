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
 el('play').click()
 await wait(2300)
 document.querySelector('[data-gear=down]').click()
 await wait(2400)
 const checks=[document.body.dataset.state,el('timer').textContent,el('gearValue').textContent]
 await fetch('/flight?d='+encodeURIComponent(checks.join(' / ')))
 el('cam').click(); el('cam').click()
 await wait(2400)
 await fetch('/instruments?d='+encodeURIComponent([document.body.className,el('scene').getContext('webgl2').getError(),document.body.dataset.trace].join(' / ')))
 const trace=async(n,label,name)=>{
   window.dispatchEvent(new KeyboardEvent('keydown',{code:'Digit'+n}))
   el('cam').click()
   const until=Date.now()+30000
   // Sample deep inside the cloud, not a momentary wisp at its edge.
   // Give WebKit two actual frames to present and recheck, even at low FPS.
   const match=()=>el('flowState').textContent===label&&(n===6?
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
 await trace(6,'凝结云','transonic')
 await trace(7,'穿云','cloud')
})()
</script>`
const page=readFileSync('dist/index.html','utf8').replace('</body>',()=>script+'</body>')
const timeout=setTimeout(()=>{console.log('Timed out');process.exit(1)},100000)
const names={flight:'13-safari-flight',instruments:'14-safari-cockpit',transonic:'35-safari-transonic',cloud:'36-safari-cloud'}
const expected={flight:/flight.*已放下/,instruments:/cockpit.* \/ 0 \/ [01]/,transonic:/凝结云.* \/ 0$/,cloud:/穿云.* \/ 0$/}
const server=createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});res.end(page);return}
 const key=req.url.split('?')[0].slice(1)
 if(Object.hasOwn(names,key)){
   const final=key==='cloud'
   const file=resolve('.build/qa/'+names[key]+'.png')
   if(!expected[key].test(decodeURIComponent(req.url)))process.exitCode=1
   console.log(decodeURIComponent(req.url))
   execFileSync('xcrun',['simctl','io',udid,'screenshot',file],{stdio:'inherit'})
   if(final){clearTimeout(timeout);setTimeout(()=>{server.close();server.closeAllConnections()},500)}
 }
 res.writeHead(204);res.end()
})
server.listen(4187,'127.0.0.1',()=>execFileSync('xcrun',['simctl','openurl',udid,'http://127.0.0.1:4187/']))
