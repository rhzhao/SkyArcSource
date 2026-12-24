import {spawn} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
export const Q=process.env.Q,P=process.env.P;
export const file=pathToFileURL;
export async function browser(name='audit'){
 let profile=fs.mkdtempSync(path.join(Q,'tmp',name+'-'));
 const proc=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
  '--headless=new','--remote-debugging-pipe','--disable-gpu','--no-default-browser-check','--no-first-run','--disable-background-networking','--disable-component-update','--disable-extensions','--disable-sync','--disable-breakpad','--no-pings','--disable-default-apps','--disable-field-trial-config','--disable-client-side-phishing-detection','--disable-domain-reliability','--password-store=basic','--use-mock-keychain','--disable-features=OptimizationHints,MediaRouter,AutofillServerCommunication,Translate,GlobalMediaControls','--host-resolver-rules=MAP * ~NOTFOUND','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe','pipe','pipe']});
 let cnt=0,sessionId,part='',todo=new Map(),logs=[],errs=[],stopped=false;
 proc.stderr.pipe(fs.createWriteStream(Q+'/qa/'+name+'.chrome.log'))
 proc.on('exit',(code,signal)=>{stopped=true;for(let p of todo.values())p.reject(new Error('Chrome closed '+code+' '+signal));todo.clear()});
 proc.stdio[4].setEncoding('utf8');
 proc.stdio[4].on('data',b=>{
  let parts=(part+b).split('\0');part=parts.pop();
  for(const item of parts){
   const msg=JSON.parse(item);
   if(msg.id&&todo.has(msg.id)){const p=todo.get(msg.id);todo.delete(msg.id);msg.error?p.reject(new Error(JSON.stringify(msg.error))):p.resolve(msg.result)}
   else if(msg.method==='Runtime.exceptionThrown')errs.push(msg.params.exceptionDetails.exception?.description||msg.params.exceptionDetails.text);
   else if(msg.method==='Runtime.consoleAPICalled')logs.push(msg.params.args.map(a=>a.value||a.description).join(' '));
   else if(msg.method==='Log.entryAdded'&&msg.params.entry.level==='error')errs.push(msg.params.entry.text+' '+(msg.params.entry.url||'').slice(0,160));
  }
 });
 function send(method,params={},session=sessionId){return new Promise((resolve,reject)=>{
  if(stopped)return reject(new Error('closed'));
  let id=++cnt;todo.set(id,{resolve,reject});proc.stdio[3].write(JSON.stringify({id,sessionId:session,method,params})+'\0');
 })}
 const {targetId}=await send('Target.createTarget',{url:'about:blank'});
 ({sessionId}=await send('Target.attachToTarget',{targetId,flatten:true}));
 await send('Page.enable');await send('Runtime.enable');await send('Log.enable');
 const evaluate=async(expression)=>{const ans=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,timeout:150000,userGesture:true});if(ans.exceptionDetails)throw new Error(ans.exceptionDetails.exception?.description||ans.exceptionDetails.text);return ans.result.value};
 const nav=async(url)=>{let r=await send('Page.navigate',{url});if(r.errorText)throw new Error(r.errorText);for(let k=0;k<200;k++){try{if(await evaluate('document.readyState==="complete" && location.href!== "about:blank"'))return}catch{}await new Promise(resolve=>setTimeout(resolve,40))}throw new Error('document not loaded')};
 const size=async(width=1320,height=940,scale=1,mobile=false)=>send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:scale,mobile});
 const shot=async(name,opts={})=>{await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))');const rd=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false,...opts});fs.writeFileSync(Q+'/qa/'+name+'.png',Buffer.from(rd.data,'base64'))};
 const close=async()=>{if(!stopped)try{await send('Browser.close',{},null)}catch{}if(!stopped)try{await send('Browser.close',{},'')}catch{}if(!stopped)proc.kill('SIGTERM')};
 return {send,size,evaluate,nav,logs,errs,shot,close,proc};
}
