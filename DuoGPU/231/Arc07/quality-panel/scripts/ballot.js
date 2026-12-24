const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const N=DECK.length,slot='arc07-quality-'+ID, label={X:'甲',Y:'乙'},meaning=['','不接受','有干扰','勉强','自然','满意'],modes={same:'没看出差别',diff:'看出了差别',motion:'静图难判断'},choices=['暂未选择','优先看动态','保留观察','不再考虑'];
const GKEYS=['F219','P1B','FT','FH','FB','GS','X2','TILE','D3','V'];
const blank=()=>({mode:'',X:null,Y:null,motion:false,note:''});
const empty=()=>({id:ID,at:0,locked:false,answers:DECK.map(blank),decisions:{},saved:0});
const esc=t=>String(t).replace(/[&<>"']/g,c=>({'<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const score=v=>Number.isInteger(v)&&v>=1&&v<=5;
const complete=a=>a.mode==='motion'||(!!a.mode&&score(a.X)&&score(a.Y));
const okay=x=>{if(!x||x.id!==ID||!Array.isArray(x.answers)||x.answers.length!==N||typeof x.locked!=='boolean'||!Number.isInteger(x.at)||x.at<0||x.at>=N||!x.decisions||Array.isArray(x.decisions)||typeof x.decisions!=='object')return false;
 if(Object.keys(x.decisions).some(k=>!GKEYS.includes(k)||!choices.includes(x.decisions[k]))||(!x.locked&&Object.keys(x.decisions).length))return false;
 return x.answers.every(a=>a&&typeof a==='object'&&['','same','diff','motion'].includes(a.mode)&&typeof a.motion==='boolean'&&typeof a.note==='string'&&a.note.length<=220&&[a.X,a.Y].every(v=>score(v)||v===null)&&(!['motion',''].includes(a.mode)||a.X===null&&a.Y===null)&&(a.mode!=='motion'||a.motion)&&(a.mode!=='same'||a.X===a.Y)&&(!x.locked||complete(a)))};
const prune=x=>({id:x.id,at:x.at,locked:x.locked,answers:x.answers.map(({mode,X,Y,motion,note})=>({mode,X,Y,motion,note})),decisions:{...x.decisions},saved:Number(x.saved)||0});
let state=empty(), allowStore=true, conflict=false, failRead=false;
try{const s=localStorage.getItem(slot);if(s){const v=JSON.parse(s);if(okay(v))state=prune(v);else failRead=true}}catch(e){allowStore=false}
let index=state.at,side='X',seen=new Set(),epoch=0,ready=false,zoomed=false,objects=[],archive=null,keys=null,groupInfo=null;
const count=()=>state.answers.filter(complete).length, current=()=>state.answers[index], el=id=>document.getElementById(id);
const modal=el('modal'), content=el('content');
const note=t=>{const a=el('toast');a.textContent=t;a.hidden=false;clearTimeout(note.tick);note.tick=setTimeout(()=>a.hidden=true,2800)};
function status(){
 const a=el('storage');a.classList.toggle('warn',!allowStore||conflict||failRead);
 a.textContent=conflict?'另一个窗口已更改进度。请先导出本页记录，关闭其他窗口后刷新，再恢复评分。':failRead?'旧记录格式异常，请先导出本页进度。':!allowStore?'当前只在本页保留，请关闭前导出评分。':state.saved?'已保存在此浏览器 · 换浏览器前请导出':'仅保存在本机 · 可以分次完成';
 if(el('saveSummary')){el('saveSummary').className=a.className;el('saveSummary').textContent=a.textContent}
}
function persist(){
 state.at=index;state.saved=Date.now();
 if(allowStore&&!conflict&&!failRead){try{localStorage.setItem(slot,JSON.stringify(state))}catch{allowStore=false}}
 status();progress()
}
window.addEventListener('storage',e=>{if(e.key===slot&&e.newValue!==JSON.stringify(state)){conflict=true;status();note('检测到其他窗口，请导出本页记录后再继续。')}});
function progress(){
 if(el('cnt'))el('cnt').textContent=count()+' / '+N;
 el('track').innerHTML=[0,1,2].map(k=>'<div>'+state.answers.slice(k*8,k*8+8).map((v,i)=>'<i class="'+(k*8+i===index?'mark':complete(v)?'answered':'')+'"></i>').join('')+'</div>').join('');
}
function big(on){document.body.classList.toggle('big',on);el('focus').querySelector('span').textContent=on?'退出':'大图';el('focus').setAttribute('aria-pressed',String(on));if(on){el('ballot').inert=true;el('evidence').inert=true;el('surface').focus({preventScroll:true})}else{el('ballot').inert=false;el('evidence').inert=false}}
function dialog(t,html){
 big(false);el('modtitle').textContent=t;content.innerHTML=html;if(!modal.open)modal.showModal();modal.scrollTop=0;el('close').focus({preventScroll:true})
}
el('close').onclick=()=>modal.close();
el('help').onclick=()=>dialog('怎么评？','<p>同一机位有甲、乙两张。先用平时看游戏的距离和亮度看全图，再点击画面或按空格切换。适合横屏或大屏，尽量使用同一块屏幕。无需找不同。</p><h3>只打你自己的画质分</h3><p>看不出差别时给两图一个共同分。分数指画面本身的满意程度，所以两张都不喜欢也可以同给低分。看得出差别时分别打分，依然可以同分。</p><p>1 不接受　2 有干扰　3 勉强　4 自然　5 满意</p><p>想看运动后再定，可选「静图难判断」暂不评分，或者打完分后勾选想看飞行画面。「暂跳」不算答完。每组 8 题，可随时打开题单修改。</p><h3>最后才揭晓</h3><p>题目中混有对照。24 题都处理后，再由你决定是否封卷。封卷前不标版本或差点，封卷后可看原图、来源和局部，但初评不再改动。建议先保存一份评分文件。</p><p>快捷键　← 甲　→ 乙　空格切换　F 大图　Esc 退出大图。聚焦按钮时也可用回车操作。</p><p>本页离线运行。保存与恢复只使用自己的设备，不会自动回传分数。</p>');
const stamp=i=>DECK[i].id;
function describe(a){return complete(a)?a.mode==='motion'?'看动态':a.mode==='same'?'同分 '+a.X:'甲 '+a.X+' · 乙 '+a.Y:a.mode||a.note?'未填完':'待评'}
function listPage(){
 if(state.locked){showResults();return}
 const n=count();
 let s='<p>已处理 '+n+' / 24　·　'+state.answers.filter(a=>a.mode==='motion').length+' 题留待动态。点题号可以返回修改。</p>';
 for(let g=0;g<3;g++)s+='<h3>第 '+(g+1)+' 组</h3><div class="itemlist">'+state.answers.slice(8*g,8*g+8).map((a,t)=>'<button data-jump="'+(g*8+t)+'" class="'+(complete(a)?'filled ':'')+(g*8+t===index?'here':'')+'"><strong>'+stamp(g*8+t)+'</strong><em>'+describe(a)+'</em></button>').join('')+'</div>';
 s+='<div class="row"><button data-save>保存副本</button>'+(n===N?'<button class="primary" id="seal">核对并封卷 →</button>':'<button class="primary" id="todo">继续未答题 →</button>')+'</div>';
 dialog('我的题单',s);bindJumps();content.querySelector('[data-save]').onclick=downloadFile;
 if(n===N)el('seal').onclick=sealPage;
 else el('todo').onclick=()=>go(state.answers.findIndex(a=>!complete(a)));
}
function sealPage(){
 if(count()!==N||state.locked)return;
 dialog('封卷后揭晓版本','<p>已打分 '+state.answers.filter(a=>score(a.X)&&score(a.Y)).length+' 题，静图难判断 '+state.answers.filter(a=>a.mode==='motion').length+' 题。共 '+state.answers.filter(a=>a.motion).length+' 题希望看动态。</p><p>确认后将保留你的原始打分，揭晓版本并开放差异定位。对照和重复题单列。之前导出的盲评草稿不再覆盖本次结果。</p><div class="row"><button id="again">再检查</button><button data-save>先保存</button><button class="primary" id="confirm">确认封卷并揭晓</button></div>');
 el('again').onclick=listPage;content.querySelector('[data-save]').onclick=downloadFile;
 el('confirm').onclick=()=>{if(count()!==N||state.locked)return;state.locked=true;persist();modal.close();showResults()};
}
function bindJumps(){for(const b of $$('[data-jump]'))b.onclick=()=>go(+b.dataset.jump)}
function advance(skip){
 if(state.locked||!skip&&(!complete(current())||seen.size<2||!ready))return;
 if(count()===N){listPage();return}
 let j=index+1;
 if(j>=N||!skip){for(let k=1;k<=N;k++){let l=(index+k)%N;if(!complete(state.answers[l])){j=l;break}}}
 if(j===index){listPage();return}
 if(!skip&&Math.floor(j/8)>Math.floor(index/8)&&state.answers.slice(0,8*(Math.floor(index/8)+1)).every(complete)){
  dialog('这组已完成','<p>你已经处理了 '+count()+' 题。可以休息一下，或者接着看下一组。'+(allowStore&&!conflict&&!failRead?'进度已保存在这个浏览器。':'关闭前请先导出评分。')+'</p><div class="row"><button data-save>保存副本</button><button id="toc">检查题单</button><button class="primary" id="continue">下一组 →</button></div>');
  el('continue').onclick=()=>go(j);el('toc').onclick=listPage;content.querySelector('[data-save]').onclick=downloadFile;return
 }
 go(j)
}
function paintScore(){
 const a=current(), open=ready&&!state.locked&&seen.size===2;
 el('fields').disabled=!open;el('back').disabled=index===0;
 for(const b of $$('[data-mode]'))b.setAttribute('aria-pressed',String(b.dataset.mode===a.mode));
 const same=a.mode==='same',hold=a.mode==='motion';
 el('rate').hidden=hold;el('motionMessage').hidden=!hold;el('want').hidden=hold;
 el('motion').checked=a.motion;el('rowY').hidden=same;el('labelX').textContent=same?'两张':'甲';
 el('both').querySelector('[data-line="X"]').setAttribute('aria-label',same?'两张的共同评分':'甲的评分');
 for(const b of $$('[data-score]')){
  b.disabled=!open||!a.mode||hold;
  b.setAttribute('aria-pressed',String(+b.dataset.score===a[b.parentNode.dataset.line]));
 }
 if(el('note').value!==a.note)el('note').value=a.note;
 el('gating').textContent=!ready?'两张原图载入后才能评分':!open?'切换到乙，之后就能评分':!a.mode?'先选你有没有看出差别':!complete(a)?same?'请给两张画面一个共同分数':'请分别给甲、乙打分':hold?'不打分，记在动态复看清单里':'本题已记下，可随时返回修改';
 el('next').disabled=!open||!complete(a);
 el('next').textContent=count()===N?'核对题单 →':(index+1)%8===0?'检查进度 →':'记下并继续 →';
}
for(const line of $$('[data-line]')){
 line.innerHTML=meaning.slice(1).map((word,i)=>'<button type="button" data-score="'+(i+1)+'" aria-label="'+(i+1)+' 分，'+word+'" title="'+word+'">'+(i+1)+'</button>').join('');
 for(const b of line.children)b.onclick=()=>{
  const a=current();if(!ready||state.locked||seen.size!==2||!['diff','same'].includes(a.mode))return;
  a[line.dataset.line]=+b.dataset.score;if(a.mode==='same')a.X=a.Y=+b.dataset.score;
  persist();paintScore()
 }
}
for(const b of $$('[data-mode]'))b.onclick=()=>{
 const a=current();if(state.locked||seen.size!==2||!ready||b.dataset.mode===a.mode)return;
 const m=b.dataset.mode;if(a.mode==='motion'||m==='motion')a.motion=m==='motion';
 a.mode=m;a.X=a.Y=null;persist();paintScore()
};
el('note').oninput=e=>{if(!ready||state.locked||seen.size!==2)return;current().note=e.target.value;persist()};
el('motion').onchange=e=>{if(!ready||state.locked||seen.size!==2||current().mode==='motion')return;current().motion=e.target.checked;persist()};
el('back').onclick=()=>go(index-1);
el('skip').onclick=()=>advance(true);
el('next').onclick=()=>advance(false);
el('overview').onclick=listPage;
const pinned=new Set();
function revoke(){objects.forEach(u=>{if(!pinned.has(u))URL.revokeObjectURL(u)});objects=[]}
function packCRC(buf){
 if(!packCRC.t)packCRC.t=Uint32Array.from({length:256},(_,i)=>{for(let j=0;j<8;j++)i=i&1?0xedb88320^(i>>>1):i>>>1;return i>>>0});
 let c=0xffffffff;for(let i=0;i<buf.length;i++)c=packCRC.t[(c^buf[i])&255]^(c>>>8);return (c^0xffffffff)>>>0
}
async function readPack(f){
 const idx=new Map(),dec=new TextDecoder(),tail=new DataView(await f.slice(-22).arrayBuffer());
 if(tail.byteLength!==22||tail.getUint32(0,true)!==0x06054b50)throw Error('请选原始 ZIP 文件');
 const len=tail.getUint32(12,true),start=tail.getUint32(16,true);
 if(len>131072||start+len>f.size)throw Error('文件目录不完整');
 const dir=new DataView(await f.slice(start,start+len).arrayBuffer());let p=0;
 while(p<len){
  if(dir.getUint32(p,true)!==0x02014b50)throw Error('无法识别文件目录');
  const n=dir.getUint16(p+28,true),x=dir.getUint16(p+30,true),c=dir.getUint16(p+32,true);
  const name=dec.decode(new Uint8Array(dir.buffer,p+46,n));
  if(name.startsWith('photos/')){
   const size=dir.getUint32(p+24,true),off=dir.getUint32(p+42,true);
   if(dir.getUint16(p+10,true)!==0||size>20000000||off+size>start||idx.has(name))throw Error('请勿重新压缩原图包');
   idx.set(name,{size,off})
  }
  p+=46+n+x+c
 }
 if(idx.size!==48||DECK.some(x=>x.raw.some((n,i)=>idx.get(n)?.size!==x.sizes[i])))throw Error('文件与本次题单不匹配');
 return {idx,f}
}
async function original(i,j,pack){
 const item=DECK[i],name=item.raw[j];
 if(!pack)return name;
 const {size,off}=pack.idx.get(name);
 const h=new DataView(await pack.f.slice(off,off+30).arrayBuffer());
 if(h.getUint32(0,true)!==0x04034b50)throw Error('目录损坏');
 const start=off+30+h.getUint16(26,true)+h.getUint16(28,true);
 const blob=pack.f.slice(start,start+size,'image/png'),buffer=await blob.arrayBuffer();
 if(packCRC(new Uint8Array(buffer))!==item.crc[j])throw Error('原图与编号不符');
 if(window.crypto?.subtle){
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer)),k=>k.toString(16).padStart(2,'0')).join('');
  if(digest!==item.sha[j])throw Error('原图的内容与编号不符')
 }
 return URL.createObjectURL(blob)
}
el('pack').onchange=async e=>{
 const file=e.target.files[0];if(!file)return;e.target.value='';const n=epoch;
 try{const a=await readPack(file);if(n!==epoch)return;archive=a;go(index)}
 catch(e){el('bad').textContent=e.message}
};
el('retry').onclick=()=>{archive=null;go(index)};
function show(k){
 if(!ready)return;side=k;
 const imgs=el('scene').children;
 // Only the top layer changes visibility. Neither image is faded, filtered or resized separately.
 imgs[1].style.visibility=k==='Y'?'visible':'hidden';imgs[0].setAttribute('aria-hidden',String(k!=='X'));imgs[1].setAttribute('aria-hidden',String(k!=='Y'));
 seen.add(side);for(const b of $$('[data-side]'))b.setAttribute('aria-pressed',String(b.dataset.side===side));
 el('flip').innerHTML='切换到'+(k==='X'?'乙':'甲')+' <kbd>空格</kbd>';
 el('tip').textContent='正在看'+label[k]+'　·　'+(zoomed?'放大查看差异位置':state.locked?'点击图片切换':seen.size===2?'已看过两张':'点图切换至乙');
 if(!state.locked)paintScore()
}
function inspect(on){
 if(!state.locked||!ready)return;
 const h=keys[index];zoomed=!!on&&!!h.xy;
 el("helper").textContent=zoomed?"原色局部 · 6 倍定位":"全图等比例显示 · 不裁剪";const wrap=el('scene');wrap.classList.toggle('inspect',zoomed);el('fit').hidden=!zoomed;
 el('zoom').hidden=!h.xy||zoomed;
 for(const im of wrap.children){
  for(const key of ['left','top','width','height'])im.style[key]='';
  if(zoomed){
   const k=6;im.style.width=h.w*k+'px';im.style.height=h.h*k+'px';
   im.style.left='calc(50% - '+((h.xy[0]+.5)*k)+'px)';im.style.top='calc(50% - '+((h.xy[1]+.5)*k)+'px)'
  }
 }
 show(side)
}
el('fit').onclick=()=>inspect(false);el('zoom').onclick=()=>inspect(true);
function toggle(){show(side==='X'?'Y':'X')}
el('focus').onclick=()=>big(!document.body.classList.contains('big'));
el('surface').onclick=toggle;el('flip').onclick=toggle;
for(const b of $$('[data-side]'))b.onclick=()=>show(b.dataset.side);
document.addEventListener('keydown',e=>{
 if(modal.open||el('play').hidden||e.altKey||e.ctrlKey||e.metaKey||/TEXTAREA|SELECT|INPUT/.test(e.target.tagName))return;
 if(e.key==='Escape'){big(false);return}
 if(!ready)return;
 if(e.key===' '){e.preventDefault();if(!e.repeat)toggle()}
 else if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(e.key==='ArrowLeft'?'X':'Y')}
 else if(e.key.toLowerCase()==='f'&&!e.repeat)big(!document.body.classList.contains('big'))
});
async function go(i,initial=false){
 if(!Number.isInteger(i)||i<0||i>=N)return;
 if(modal.open)modal.close();big(false);
 const tick=++epoch, q=DECK[i];index=i;ready=false;side='X';seen.clear();zoomed=false;
 el('results').hidden=true;el('play').hidden=false;el('evidence').hidden=!state.locked;el('ballot').hidden=state.locked;
 el('helper').textContent='全图等比例显示 · 不裁剪';el('scene').className='';el('scene').replaceChildren();revoke();el('surface').disabled=true;
 el('fault').hidden=true;el('bad').textContent='';el('loading').hidden=false;
 el('tip').textContent='载入原图中…';el('flip').innerHTML='切换到乙 <kbd>空格</kbd>';el('zoom').hidden=el('fit').hidden=true;
 for(const b of $$('[data-side],#flip'))b.disabled=true;
 for(const b of $$('[data-side]'))b.setAttribute('aria-pressed',String(b.dataset.side==='X'));
 el('seq').textContent=q.id;el('phase').textContent=state.locked?'复看':('第 '+(1+Math.floor(i/8))+' 组');
 el('ordinal').textContent='第 '+(1+Math.floor(i/8))+' 组   ·   '+(i%8+1)+' / 8';
 if(!initial)persist();else{progress();status()}
 if(state.locked)explain(i);else paintScore();
 window.scrollTo(0,0);
 const urls=[];const pack=archive;
 try{
  const all=await Promise.allSettled([0,1].map(async j=>{
   const u=await original(i,j,pack);if(pack)urls.push(u);
   const im=new Image();im.alt=q.id+' · '+(j?'乙':'甲');im.draggable=false;
   im.decoding='async';im.src=u;
   await im.decode();
   if(im.naturalWidth!==q.w||im.naturalHeight!==q.h)throw Error('原图尺寸不符');
   return im
  }));
  if(all.some(a=>a.status!=='fulfilled'))throw Error('请核对随附照片是否齐全');
  if(epoch!==tick){urls.forEach(u=>URL.revokeObjectURL(u));return}
  objects=urls;el('scene').replaceChildren(...all.map(x=>x.value));
  el('loading').hidden=true;ready=true;el('surface').disabled=false;
  for(const b of $$('[data-side],#flip'))b.disabled=false;
  if(state.locked){el('zoom').hidden=!keys[i].xy;for(const link of $$('[data-original]')){
    link.href=all[+link.dataset.original].value.src;
    if(pack){link.download=q.raw[+link.dataset.original].split('/').pop();link.textContent+=' ↓';link.title='保存原始 PNG';link.onclick=()=>pinned.add(link.href)}
   }}
  show('X')
 }catch(e){
  urls.forEach(u=>URL.revokeObjectURL(u));if(epoch!==tick)return;
  ready=false;el('loading').hidden=true;el('fault').hidden=false;el('tip').textContent='未载入原图，评分已停用';
  if(pack)el('bad').textContent='原图包校验失败，请重新选择完整文件。'
 }
}

