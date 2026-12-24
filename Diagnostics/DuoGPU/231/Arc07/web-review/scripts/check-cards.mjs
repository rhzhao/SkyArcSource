import {browser,Q,file} from './browser.mjs';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const dest=process.env.DEST||Q+'/stage',name=process.argv[2]||'cards';
const b=await browser(name),results={hash:createHash('sha256').update(fs.readFileSync(dest+'/closeups.html')).digest('hex'),runs:[]};
const check=async()=>{
 const test=(value,label)=>{if(!value)throw new Error(label)};
 let count=0,mem=[];
 for(let [i,obj]of items.entries()){
  $('picker').children[i].click();
  test(pos===i&&$('report').getAttribute('href')==='index.html#pair-'+obj.id&&$('title').innerText.startsWith(obj.id),'index '+obj.id);
  $('pin').checked=false;$('pin').click();test($('shots').classList.contains('pin'),'pin');
  for(let [j,key] of ['strong','crowd'].entries()){
   $(key).click();test(which===j,'selector');
   let m=obj.region[j];
   for(let x of [4,8,16]){
    document.querySelector('button[data-x="'+x+'"]').click();
    for(let [ix,s]of ['L','R'].entries()){
     let id=obj.id+'-'+s,a=$('full'+s),u=$('roi'+s);
     await Promise.all([a.decode(),u.decode()]);
     test(a.alt.startsWith(id)&&u.alt.startsWith(id)&&a.currentSrc===obj[s].thumb&&u.currentSrc===m[s]&&u.naturalWidth===65&&u.naturalHeight===51&&a.offsetWidth&&a.offsetHeight&&u.offsetWidth,'visible '+id);
     test($('rgb'+s).textContent==='RGB '+m.rgb.slice(3*ix,3*ix+3).join(' · '),'rgb '+id);
     let r=u.getBoundingClientRect(),bo=u.parentNode.getBoundingClientRect();
     test(Math.abs((r.left+(m.px+.5)*x)-(bo.left+.5*bo.width))<1&&Math.abs((r.top+(m.py+.5)*x)-(bo.top+.5*bo.height))<1,'centre '+id);
     count++
    }
   }
  }
  test(document.documentElement.scrollWidth<=innerWidth+1,'overflow');
  mem.push(obj.id)
 }
 return {groups:mem,count}
};
try{
 for(let w of [360,390,728,1240]){
   await b.size(w,912,1,w<480);
   await b.nav(file(dest+'/closeups.html').href+'?w='+w);
   let rr=await b.evaluate('('+check.toString()+')()');
   assert.equal(rr.count,144);assert.equal(rr.groups.length,12);assert.equal(b.errs.length,0);
   console.log(w,rr.count);
   results.runs.push({w,...rr});
   if(w===728){await b.evaluate("document.querySelector('[data-case=\"271\"]').click();document.querySelector('[data-x=\"8\"]').click();document.getElementById('pin').click();Promise.all(Array.from(document.images,i=>i.decode())).then(()=>true)");await b.shot(name+'-271')}
 }
 results.passed=true;
}finally{fs.writeFileSync(Q+'/qa/'+name+'.json',JSON.stringify(results,null,1));await b.close()}

