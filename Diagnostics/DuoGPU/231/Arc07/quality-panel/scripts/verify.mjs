import {browser,Q,file} from './browser.mjs';import fs from 'node:fs';import {createHash} from 'node:crypto';import assert from 'node:assert/strict';
const path=process.env.OUT+'/index.html',name=process.argv[2]||'audit',size=Number(process.argv[3]||1300),archive=process.argv[4]==='pack',b=await browser(name),src=fs.readFileSync(Q+'/scripts/check.js','utf8'),out=Q+'/qa/'+name;
try{
 await b.size(size,size<540?844:920,1,size<540);
 let target=path;if(archive){target=Q+'/tmp/audit-standalone.html';fs.copyFileSync(path,target)}
 await b.nav(file(target).href);
 if(archive){
  await b.evaluate('new Promise(r=>setTimeout(r,280))');assert.equal(await b.evaluate('!ready && !el("fault").hidden && el("fields").disabled && el("next").disabled'),true);
  const root=(await b.send('DOM.getDocument')).root.nodeId, nodeId=(await b.send('DOM.querySelector',{nodeId:root,selector:'#pack'})).nodeId;
  await b.send('DOM.setFileInputFiles',{nodeId,files:[process.env.OUT+'/Arc07-24.zip']});
 }
 let info=await b.evaluate('('+src+')()');info.errors=b.errs.filter(x=>!archive||!x.includes('ERR_FILE_NOT_FOUND'));info.browser=(await b.send('Browser.getVersion')).product;
 assert.equal(info.archive,archive);
 info.html=createHash('sha256').update(fs.readFileSync(path)).digest('hex');
 fs.writeFileSync(out+'.json',JSON.stringify(info,null,2));console.log(name,info.browser,info.id,info.before.length,info.after.length,info.errors.slice(0,2));
 assert.equal(info.errors.length,0);
 if(size>1000){await b.shot('05-Results');await b.evaluate('go(10)');await b.evaluate('el("zoom").click()');await b.shot('06-Magnifier')}
 if(!archive){await b.nav(file(target).href+'?reloaded');await b.evaluate('new Promise(r=>setTimeout(r,200))');console.log('sealed reload?',await b.evaluate('[state.locked,count(),!!keys]'))}
} catch(e){console.error(b.errs.slice(-3));throw e}finally{await b.close()}
