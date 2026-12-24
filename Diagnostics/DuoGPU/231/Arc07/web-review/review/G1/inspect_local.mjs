/* CPU only, dedicated process and a private pipe serving only this directory's static pages. */
import {spawn} from 'node:child_process'
import {once,EventEmitter} from 'node:events'
import {writeFileSync,readdirSync,existsSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
const root=process.cwd(), tmp=root+'/.runtime'
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
'--headless','--disable-gpu','--use-gl=disabled','--disable-3d-apis','--disable-webgl','--disable-software-rasterizer',
'--disable-background-networking','--disable-extensions','--disable-sync','--disable-default-apps','--disable-component-update','--no-first-run','--no-default-browser-check',
'--disable-javascript','--disable-breakpad','--disable-crash-reporter','--host-resolver-rules=MAP * ~NOTFOUND','--hide-scrollbars','--user-data-dir='+tmp+'/profile','--disk-cache-dir='+tmp+'/cache','--remote-debugging-pipe','about:blank'
],{env:{...process.env,HOME:tmp,TMPDIR:tmp},stdio:['ignore','ignore','inherit','pipe','pipe']})
let buffer='', serial=0
const events=new EventEmitter()
chrome.stdio[4].setEncoding('utf8')
chrome.stdio[4].on('data', chunk=>{
   buffer+=chunk
   let end
   while ((end=buffer.indexOf('\0'))>=0) {
      const response=JSON.parse(buffer.slice(0,end)); buffer=buffer.slice(end+1)
      events.emit(String(response.id || response.method),response)
   }
})
async function call(method,params={},sessionId){
   const id=++serial, task=once(events,String(id))
   chrome.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')
   const [result]=await task
   if(result.error) throw Error(JSON.stringify(result.error))
   return result.result
}
try {
   const {targetId}=await call('Target.createTarget',{url:'about:blank'})
   const {sessionId}=await call('Target.attachToTarget',{targetId,flatten:true})
   await call('Page.enable',{},sessionId)
   await call('Emulation.setDeviceMetricsOverride',{width:1560,height:1250,deviceScaleFactor:1,mobile:false},sessionId)
   for(const page of readdirSync('pages').filter(p=>p.endsWith('.html')).sort()){
      const png='pages/'+page.slice(0,-5)+'.png'
      if(existsSync(png))continue
      const ok=once(events,'Page.loadEventFired')
      await call('Page.navigate',{url:pathToFileURL(root+'/pages/'+page).href},sessionId)
      await ok
      const {data}=await call('Page.captureScreenshot',{format:'png',fromSurface:true},sessionId)
      const pixels=Buffer.from(data,'base64')
      writeFileSync(png,pixels)
      console.log(png,pixels.length)
   }
   await call('Target.closeTarget',{targetId})
} finally {
   await call('Browser.close')
}
