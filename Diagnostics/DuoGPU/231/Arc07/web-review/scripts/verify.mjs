import {browser,Q,P,file} from './browser.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
let name=process.argv[2]||'validation',dest=process.env.DEST||Q+'/stage',tag=process.argv[3]||'both',count=0;
const b=await browser(name);
const capture=Q+'/qa/'+name,stored=JSON.parse(fs.readFileSync(Q+'/qa/enriched.json'));
const result={name,hash:createHash('sha256').update(fs.readFileSync(dest+'/index.html')).digest('hex'),chrome:(await b.send('Browser.getVersion')).product,runs:{},errors:[]};
const save=()=>{result.errors=b.errs.slice(0,3);fs.writeFileSync(capture+'.json',JSON.stringify(result,null,1))}
const test=async (emd,sz=1250)=>{
 let key=emd?'inline':'file';let stats={width:sz,rows:[],sheets:0};result.runs[key]=stats;
 await b.size(sz,1080,1,sz<480);
 await b.nav(file(dest+'/index.html').href+(emd?'?embedded=1':'')+'#pair-001');
 const ev=b.evaluate;let head=await ev('({ready:document.readyState,a:typeof loadPair,d:document.images.length,sel:document.querySelector("#number").options.length,hash:location.hash})');
 assert.equal(head.sel,403,JSON.stringify([head,b.errs]));console.log(key,head);
 await ev(String.raw`window.probe=async function(i){
 let a=pic[i];const expect=(ok,err)=>{if(!ok)throw new Error(a.id+' '+err)};
 let validate=async im=>{await im.decode();let r=im.getBoundingClientRect();expect(r.width>0&&r.height>0&&im.naturalWidth>0&&im.complete&&getComputedStyle(im).visibility==='visible'&&getComputedStyle(im).display!=='none','image not visible '+im.id)};
 let done=loadPair(i);if(done)await done;
 expect(a.id===pad(i+1)&&currentPair===i&&+sel.value===i,'id order');
 if(i%60===0||i===pic.length-1){await new Promise(r=>setTimeout(r,435));expect(location.hash==='#pair-'+a.id,'hash '+location.hash)}
 expect(!pending&&canFile===fullImage,'source status '+$('imgstate').textContent);
 expect($('facts').querySelector('b').textContent===int(a.count),'metrics');
 expect($('zoomWrap').hidden===(a.count===0),'loupe');
 expect($('dots').innerHTML.length===0,'marks');
 expect($('returnPoint').hidden===(i<270||i>274),'return');
 let summary={id:a.id,left:0,right:0,valid:0,windows:0,urls:[],source:[]};
 await Promise.all(sides.map(async s=>{
  let im=$('i'+s);await validate(im);
  let fn=filename(a,s),url=$('o'+s.toLowerCase()).href;
  expect(im.alt.startsWith(fn),'caption');
  expect(url.endsWith('originals/'+fn),'url');
  if(canFile)expect(im.currentSrc===url&&im.naturalWidth===a.width&&im.naturalHeight===a.height,'full PNG '+s+' '+im.naturalWidth);
  else expect(im.currentSrc===thumb(a,s)&&[128,320,520].includes(im.naturalWidth),'inline '+s);
  summary[s==='L'?'left':'right']=im.naturalWidth;summary.valid++;
 }));
 summary.urls=sides.map(s=>$('o'+s.toLowerCase()).getAttribute('href'));
 summary.source=Array.from($('hashes').querySelectorAll('a'),a=>decodeURIComponent(new URL(a.href).pathname));
 for(let ind of new Set(a.count?[a.peakIndex,a.denseIndex]:[])){
   px.value=ind;focusPixel();
   expect(Number(px.value)===ind,'point index');expect($('xy').textContent==='('+a.points[ind][0]+', '+a.points[ind][1]+')','coord');
   const key=cropName(a,ind).join('_');
   for(const [k,s]of sides.entries()){
    let im=$('z'+s);await validate(im);
    expect(fullImage?im.currentSrc===$('i'+s).currentSrc:im.currentSrc===clipAt(a,s,key),'crop source '+s);
    let r=im.getBoundingClientRect(),outer=im.parentElement.getBoundingClientRect();
    let u=a.points[ind][0]-(fullImage?0:cropName(a,ind)[0]),v=a.points[ind][1]-(fullImage?0:cropName(a,ind)[1]);
    let x=r.left+factor*(u+.5)-(outer.left+outer.width/2),y=r.top+factor*(v+.5)-(outer.top+outer.height/2);
    expect(Math.abs(x)<1.1&&Math.abs(y)<1.1,'not centred '+x+','+y);
    expect($(s.toLowerCase()+'value').textContent===a.rgb[ind].slice(3*k,3*k+3).join(' · '),'rgb '+s);
    summary.windows++
   }
 }
 expect(document.documentElement.scrollWidth<=innerWidth+1,'page overflow');
 return summary;
};true`);
 for(let i=0;i<stored.length;i+=10){
   let part=await ev('(async()=>{let t=[];for(let i='+i+';i<'+Math.min(stored.length,i+10)+';i++)t.push(await window.probe(i));return t})()');
   for(let obj of part){
    const a=stored[+obj.id-1];assert.deepEqual(obj.source,[a.rawL,a.rawR]);delete obj.source;
    assert.deepEqual(obj.urls,[a.id+'-L.png',a.id+'-R.png'].map(x=>'originals/'+x));delete obj.urls;
    stats.rows.push(obj);count+=obj.valid
   }
   save();if((i+10)%100===0||i===400)console.log(key,'photos',count,'errors',b.errs.length)
 }
 let sheet=await ev(String.raw`(async()=>{
  let seen=[];resetSheet('all');
  for(;;){
   const nodes=[...document.querySelectorAll('.sheet-card')];
   await Promise.all(nodes.flatMap(b=>[...b.querySelectorAll('img')].map(im=>im.decode())));
   for(const b of nodes){
    let a=pic[+b.dataset.showpair-1],ims=b.querySelectorAll('img');if(ims.length!==2)throw Error('wrong number '+a.id);
    for(let [n,s] of sides.entries()){let im=ims[n];if(!im.complete||im.naturalWidth<=0||!(im.offsetWidth>0)||im.currentSrc!==thumb(a,s)||!im.alt.startsWith(a.id+'-'+s))throw Error('sheet '+a.id+s);seen.push(a.id+'-'+s)}
   }
   if($('nextSheet').disabled)break;
   $('nextSheet').click()
  }
  return {seen,page:page+1}
 })()`);
 assert.deepEqual(sheet.seen,stored.flatMap(a=>['L','R'].map(s=>a.id+'-'+s)));stats.sheets=sheet.page;stats.thumbnails=sheet.seen.length;
 assert.equal(b.errs.length,0,b.errs.slice(0,3).join('\n'));save();
}
try{
 if(tag!=='inline')await test(false,1240);
 if(tag!=='file')await test(true,390);
 if(tag!=='file'){
 await b.size(800,880);await b.nav(file(dest+'/photos.html').href);
 result.static=await b.evaluate(String.raw`(async()=>{const ims=[...document.querySelectorAll('article img')];for(let start=0;start<ims.length;start+=30){await Promise.all(ims.slice(start,start+30).map(async(im,i)=>{im.loading='eager';await im.decode();let name=String(1+Math.floor((start+i)/2)).padStart(3,'0')+'-'+((start+i)%2?'R':'L')+'.png';if(!im.complete||im.naturalWidth<120||im.offsetWidth<30||im.alt!==name||im.parentNode.getAttribute('href')!=='originals/'+name)throw Error(name+' '+im.alt)}))}return ims.length})()`);
 assert.equal(result.static,806);
 await b.nav(file(dest+'/summary.html').href);
 result.short=await b.evaluate('(async()=>{let imgs=Array.from(document.images);await Promise.all(imgs.map(a=>a.decode()));return imgs.filter(x=>x.naturalWidth&&x.offsetWidth).length})()');
 assert.equal(result.short,3);
 }
 assert.equal(b.errs.length,0,b.errs.slice(0,3).join('\n'));result.passed=true;console.log('PASS',count,result.static,result.short);
}finally{save();await b.close()}

