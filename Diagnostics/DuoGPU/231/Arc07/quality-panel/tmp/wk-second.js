void (async function(){const log=m=>window.webkit.messageHandlers.results.postMessage(m);
async function check(){
 const check=(c,d)=>{if(!c)throw Error('at '+index+' '+d)},wait=async(f,limit=500)=>{for(let i=0;i<limit;i++){if(f())return true;await new Promise(r=>setTimeout(r,25))}throw Error('timeout '+f.toString().slice(0,40))};
 const click=s=>{const v=$(s);check(v&&!v.disabled,'cannot click: '+s);v.click()};
 const secret=/P1B|候选位|GS|FH|FT|FPS|帧率|初稿|裁剪建筑|同版重画|iPhone|Mac 原型|[0-9] ?ms|画外裁剪|同图对照|峰差|玻璃|变色|X2|TILE|锚点|特写|晚霞|翻转|对调|差异定位/;
 const detail={before:[],after:[],id:ID,innerWidth,archive:!!archive};
 await wait(()=>ready);check(!state.locked&&index===0&&count()===0,'not pristine');
 check(keys===null,'unlocked');check(parseCode(code(state)).answers.every(a=>!complete(a)),'pristine shortcode');
 click('#help');check(modal.open,'modal help');click('#close');
 click('#overview');check(!el('seal')&&$$('[data-jump]').length===24,'no early seal');click('#close');
 click('#skip');await wait(()=>ready);check(index===1&&count()===0,'skip');click('#back');await wait(()=>ready);check(index===0,'back');
 let prev;
 for(let i=0;i<N;i++){
  await wait(()=>ready);
  const q=DECK[i];check(index===i,'order '+i);check(q.id===String(i+1).padStart(2,'0')&&el('seq').textContent===q.id,'number');
  check(el('fields').disabled&&el('next').disabled&&seen.size===1&&side==='X','gate');
  const im=Array.from(document.images);check(im.length===2&&im.every((img,j)=>img.alt===q.id+' · '+(j?'乙':'甲')&&img.complete&&img.naturalWidth===q.w&&img.naturalHeight===q.h&&img.width>0&&img.height>0&&getComputedStyle(img).objectFit==='contain'&&(archive?img.src.startsWith('blob:'):img.src.endsWith('/'+q.raw[j]))),'source '+q.id);
  check(getComputedStyle(im[1]).visibility==='hidden','first frame');
  check(!secret.test(document.body.innerText)&&!el('zoom').offsetWidth&&!el('evidence').innerText,'disclosed '+(document.body.innerText.match(secret)||[])[0]);
  check(document.documentElement.scrollWidth<=window.innerWidth+1,'overflow');
  click('#surface');
  check(side==='Y'&&getComputedStyle(im[1]).visibility==='visible'&&!el('fields').disabled,'toggle');
  click('[data-side=X]');check(getComputedStyle(im[1]).visibility==='hidden','return');
  click('#flip');check(side==='Y','btn');
  const mode=['same','diff','motion'][i%3];click('[data-mode='+mode+']');
  if(mode!=='motion'){
   check(el('next').disabled,'zero ratings');
   click('[data-line=X] [data-score="'+(i%5+1)+'"]');
   if(mode==='diff'){check(el('next').disabled,'one rating');click('[data-line=Y] [data-score="'+((i+1)%5+1)+'"]')}
   else check(current().X===current().Y,'same');
   if(i%2===0)click('#motion')
  }
  if(i===0){el('note').value='=23 试验\\n提醒<script>alert(1)</script> 中文☁';el('note').dispatchEvent(new Event('input'));check(current().note===el('note').value,'note');click('#focus');check(document.body.classList.contains('big'),'full');click('#focus')}
  check(complete(current())&&count()===i+1&&okay(state)&&!el('next').disabled,'scored');check(wrap(parseFile(wrap(state)))===wrap(state),'file restore');check(code(parseCode(code(state)))===code(state),'short restore');
  let denied=0;try{parseFile(wrap(state).replace('"mode": "same"','"mode": "motion"'))}catch{denied++}
  try{parseCode(code(state)+'!')}catch{denied++}
  check(denied===2,'negative');
  detail.before.push([q.id,q.w,q.h,side,mode]);click('#next');
  if(i===7||i===15){check(modal.open&&el('continue'),'group end');click('#continue')}
 }
 check(modal.open&&el('seal')&&keys===null,'confirm before reveal');click('#seal');check(!state.locked&&keys===null,'double seal');click('#again');click('#seal');click('#confirm');
 check(state.locked&&keys.length===N&&el('play').hidden&&$$('[data-decide]').length===10,'results');
 check(!document.body.innerText.includes('<script>'),'note');
 const select=$('[data-decide]');select.selectedIndex=1;select.dispatchEvent(new Event('change'));
 check(okay(state)&&parseFile(wrap(state)).locked&&code(parseCode(code(state)))===code(state),'sealed roundtrip');
 check(document.documentElement.scrollWidth<=innerWidth+1,'summary width');
 const sealed=JSON.stringify(state.answers);
 for(let i=0;i<N;i++){
  await go(i);check(ready&&state.locked&&el('ballot').hidden&&!el('evidence').hidden,'revealed');
  check(!el('evidence').querySelector('script'),'note XSS');check($$('[data-original]').every((a,n)=>a.href===document.images[n].src),'raw link');
  check(el('zoom').hidden===!keys[i].xy,'locate');
  if(keys[i].xy){
   click('#zoom');check(zoomed&&el('scene').className==='inspect','zoom');
   const r=el('scene').getBoundingClientRect(),s=document.images[0].getBoundingClientRect();
   check(Math.abs(s.left+(keys[i].xy[0]+.5)*6-r.left-r.width/2)<1&&Math.abs(s.top+(keys[i].xy[1]+.5)*6-r.top-r.height/2)<1,'center');
   click('#surface');click('#fit');check(!zoomed&&getComputedStyle(document.images[1]).visibility==='visible','reset')
  }
  detail.after.push([stamp(i),keys[i].kind,keys[i].xy]);
  check(innerWidth+1>=document.documentElement.scrollWidth,'reveal width');
 }
 check(JSON.stringify(state.answers)===sealed,'immutable');click('#sum');click('#data');check(!el('restore')&&el('copytext').value===code(state),'no overwrite');
 click('#close');return detail
}

try{ log('start '+navigator.userAgent+' width '+innerWidth);let result=await check();log('pass: '+JSON.stringify(result))}
catch(err){log('fail: '+err.message+' '+err.stack)}
})()
