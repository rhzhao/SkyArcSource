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
})()
</script>`
const page=readFileSync('dist/index.html','utf8').replace('</body>',()=>script+'</body>')
const timeout=setTimeout(()=>{console.log('Timed out');process.exit(1)},55000)
const server=createServer((req,res)=>{
 if(req.url==='/'){res.writeHead(200,{'content-type':'text/html;charset=utf-8'});res.end(page);return}
 if(req.url.startsWith('/flight?')||req.url.startsWith('/instruments?')){
   const final=req.url.startsWith('/instruments?')
   const file=resolve('.build/qa/'+(final?'14-safari-cockpit.png':'13-safari-flight.png'))
   console.log(decodeURIComponent(req.url))
   execFileSync('xcrun',['simctl','io',udid,'screenshot',file],{stdio:'inherit'})
   if(final){clearTimeout(timeout);setTimeout(()=>{server.close();server.closeAllConnections()},500)}
 }
 res.writeHead(204);res.end()
})
server.listen(4187,'127.0.0.1',()=>execFileSync('xcrun',['simctl','openurl',udid,'http://127.0.0.1:4187/']))
