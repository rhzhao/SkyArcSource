import {browser,Q,file} from './browser.mjs';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const dir=fs.mkdtempSync(Q+'/tmp/downloads-');
const b=await browser('downloads');
const wait=async path=>{for(let i=0;i<100;i++){try {if(fs.statSync(path).size>50)return}catch{}await new Promise(r=>setTimeout(r,75))}throw Error('File missing '+path)};
const e=b.evaluate;
try{
 await b.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
 await b.nav(file(process.env.OUT+'/index.html').href);
 await e('go(0)');
 await e('el("surface").click();$("button[data-mode=same]").click();document.querySelectorAll("button[data-score]")[2].click();el("data").click();$("[data-save]").click()');
 let path=dir+'/Arc07-draft-01.json';await wait(path);
 let actual=fs.readFileSync(path,'utf-8');assert.equal(actual,await e('wrap(state)'));assert.equal(JSON.parse(actual).value.response.locked,false);
 await e('el("close").click();state.answers=state.answers.map((a,i)=>({mode:"diff",X:3,Y:2,motion:i%2===0,note:i===3?"=2,2":"测试"+i}));listPage();el("seal").click();el("confirm").click();el("saveResults").click();$("[data-save]").click()');
 path=dir+'/Arc07-final-24.json';await wait(path);
 actual=fs.readFileSync(path,'utf-8');assert.equal(actual,await e('wrap(state)'));assert.equal(JSON.parse(actual).value.response.locked,true);
 await e('el("csv").click()');path=dir+'/Arc07-quality.csv';await wait(path);
 const csv=fs.readFileSync(path,'utf8');assert.equal(csv.split('\r\n').length,25);assert.ok(csv.includes("27".replace("27","'=")));assert.ok(!/FPS|帧率|毫秒/.test(csv));assert.ok(csv.includes('17-Y.png'));
 await e('el("close").click();go(4)');await e('go(4)');
 assert.ok((await e('el("evidence").innerText')).includes('406.5'));
 await e('go(10)');assert.ok((await e('el("evidence").innerText')).includes('272.3'));
 const r={html:createHash('sha256').update(fs.readFileSync(process.env.OUT+'/index.html')).digest('hex'),type:'synthetic QA only, local isolated browser',dir,files:fs.readdirSync(dir),csvRows:24,heights:'ok',errors:b.errs};
 fs.writeFileSync(Q+'/qa/downloads.json',JSON.stringify(r,null,2));console.log(r)
}finally{await b.close()}
