import {browser,file,Q,P} from './browser.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const dest=process.env.DEST||Q+'/stage',name=process.argv[2]||'regress';
const b=await browser(name),results={hash:createHash('sha256').update(fs.readFileSync(dest+'/index.html')).digest('hex'),runs:[]};
const orig=fs.readFileSync(process.env.D+'/tools/delivery/qa.js','utf-8');
const older=orig.replace('window.testTab=name;activate(false)','activate(false,name)').replace(/tab\('blind'\);info\.gallery=0;[^]*?for\(let n=270;n<274;n\+\+\)\{/,"tab('blind');info.gallery=pic.length;for(let n=270;n<274;n++){").replace('info.gallery===275','info.gallery===403').replace(/ console\.log\(JSON[\s\S]+/, 'return {info,errors:errors.slice(0,12)};})()');
const extra=String.raw`(async()=>{
 let n=0;
 const c=(t,msg)=>{if(!t)throw new Error(msg);n++}, finds=k=>Array.from(document.querySelectorAll(k)), hit=k=>document.querySelector(k).click();
 const tick=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
 for(let k of Object.keys(nav)){
  hit('#tabs button[data-go='+k+']');
  c(!$(k).hidden&&Object.keys(nav).filter(id=>!$(id).hidden).length===1,'activate '+k)
 }
 hit('#tabs button[data-go=overview]');
 await Promise.all(finds('.cover-grid img').map(i=>i.decode()));
 c(finds('.cover-grid img').filter(i=>i.offsetWidth&&i.naturalWidth).length===4,'covers');
 hit('button[data-photo-section=near]');c(!$('blind').hidden,'open sheet');
 $('showallnear').click();$('clipReticle').click();c($('nearExamples').classList.contains('cross'),'centre switch');
 let roi=0;
 for(const x of finds('.nearExample')){
  let a=pic[Number(x.dataset.showpair)-1],key=cropName(a,a.peakIndex).join('_');
  for(const [j,s]of sides.entries()){
   let im=x.querySelectorAll('img')[j];await im.decode();roi++;
   c(im.complete&&im.naturalWidth===65&&im.naturalHeight===51&&im.offsetWidth===260&&im.alt.startsWith(a.id+'-'+s)&&im.currentSrc===clipAt(a,s,key),'clip '+a.id+s)
   let rgb=x.querySelectorAll('.rgb')[j].textContent;
   c(rgb===a.rgb[a.peakIndex].slice(j*3,j*3+3).join(' · '),'rgb '+a.id+s)
  }
  x.click();c(currentPair===Number(a.id)-1,'near link '+a.id)
 }
 c(roi===24,'24 in context');
 for(const [k,num]of Object.entries({all:403,diff:125,phone:47,mac:353,sample:3,candidate:46,drift:68,diagnosis:4})){
  hit('button[data-quick='+k+']');c($('found').textContent.startsWith(num+' 组'),k+' '+$('found').textContent)
 }
 hit('[data-open-index=uniqueCand]');c($('found').textContent==='29 组 · 29 组不同','29 distinct');
 c(finds('#five button').map(x=>x.dataset.showpair).join(',')==='003,017,293,296,318','peak slots');
 $('resetFilters').click();$('noRepeat').click();
 c($('found').textContent==='234 组 · 102 组不同','dedup');
 for(const [k,num]of Object.entries({same:278,tiny:69,mid:39,high:2,bright:15})){
  hit('button[data-level='+k+']');c($('found').textContent.startsWith(num+' 组'),k)
 }
 $('resetFilters').click(); $('findPair').value='229-FT';$('findPair').oninput();c($('found').textContent.startsWith('5 组'),'search');
 $('resetFilters').click();let r=0;
 for(let op of Array.from($('sets').options).slice(1)){$('sets').value=op.value;$('sets').onchange();r+=parseInt($('found').textContent,10)}
 c(r===403,'sets sum');$('resetFilters').click();
 await loadPair(26);
 c(!$('orientation').hidden&&$('diffLabel').textContent.includes('L − R'),'orientation');
 await loadPair(283);c($('metatitle').textContent.includes('反序'),'reversed');
 await loadPair(270);$('marks').checked=false;$('marks').click();c($('dots').querySelectorAll('path').length===1,'mark');
 for(let m of ['left','right','both','wipe']){
  hit('#showMode button[data-mode='+m+']');c($('stage').dataset.mode===m,'mode');
  c($('iL').hidden===(m==='right')&&$('iR').hidden===(m==='left'),'hide');
  if(m==='both')c($('dots').querySelectorAll('path').length===2,'both marks')
 }
 $('marks').click();bar.value=29;bar.oninput();c($('cur').style.left==='29%','bar');
 $('expand').click();await tick();c($('lightbox').open&&$('outsideStage').contains($('iL')),'popup');
 c($('lbNative').disabled===!fullImage,'native enabled');
 if(fullImage){$('lbNative').click();c($('stage').offsetWidth===1536,'native width')}
 $('lbFit').click();$('lbClose').click();await tick();c(!$('lightbox').open&&$('gallery').contains($('stage')),'popup closed');
 await loadPair(270);$('returnPoint').click();c(!$('detail').hidden,'point return');$('comparePair').click();c(currentPair===270&&!$('blind').hidden,'pinned pair');
 c(+$('comparePair').dataset.px===pic[270].points[+px.value][0],'focus');
 $('outline').checked=false;$('outline').click();
 for(let x of [1,4,8,16]){
  hit('button[data-factor="'+x+'"]'); c(factor===x,'factor')
 }
 $('strongest').click();c(+px.value===pic[270].peakIndex,'peak');$('busiest').click();c(+px.value===pic[270].denseIndex,'dense');
 $('prev').click();c(currentPair===269,'prev');$('next').click();c(currentPair===270,'next');
 $('diffNext').click();c(currentPair===271,'diffnext');
 await loadPair(402);c($('next').disabled,'end');
 $('diffNext').click();c(currentPair===0,'wrap');
 $('prev').click();c(currentPair===0,'first');
 await tick();c(document.documentElement.scrollWidth<=innerWidth+1,'overflow '+document.documentElement.scrollWidth);
 return {assertions:n,roi,errors:[],width:innerWidth}
})()`;
try{
 for(let [w,h,emb]of [[360,852,1],[728,940,1],[1240,936,1],[1240,904,0]]){
  await b.size(w,h,1,w<480);await b.nav(file(dest+'/index.html').href+'?embedded='+emb+'&w='+w+'#overview');
  let legacy=emb?await b.evaluate(older):{errors:[]};console.log(w,emb,legacy);
  assert.deepEqual(legacy.errors,[]);
  let add=await b.evaluate(extra);console.log(w,emb,add);
  assert.deepEqual(b.errs,[]);
  results.runs.push({w,emb,legacy,add});
 }
 results.passed=true
}finally{fs.writeFileSync(Q+'/qa/'+name+'.json',JSON.stringify(results,null,1));await b.close()}

