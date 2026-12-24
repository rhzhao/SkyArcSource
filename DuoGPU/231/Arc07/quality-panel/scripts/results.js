function download(data,name,mime='application/json'){
 const url=URL.createObjectURL(new Blob([data],{type:mime}));
 const link=document.createElement('a');link.href=url;link.download=name;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)
}
function payload(s){return JSON.stringify({format:'Arc07/1',deck:ID,response:prune(s)})}
function wrap(s){
 const value=payload(s),sum=packCRC(new TextEncoder().encode(value)).toString(16).padStart(8,'0');
 return JSON.stringify({value:JSON.parse(value),check:sum},null,2)
}
function parseFile(raw){
 const doc=JSON.parse(raw);if(doc.value?.format!=='Arc07/1'||doc.value.deck!==ID||!okay(doc.value.response)||JSON.parse(wrap(doc.value.response)).check!==doc.check)throw Error('评分文件与题单不匹配或内容不完整');
 return prune(doc.value.response)
}
function downloadFile(){download(wrap(state),'Arc07-'+(state.locked?'final':'draft')+'-'+String(count()).padStart(2,'0')+'.json')}
function code(s){
 const chunk=s.answers.map(a=>!complete(a)?'---':a.mode==='motion'?'M00':(a.mode==='same'?(a.motion?'s':'S'):(a.motion?'d':'D'))+a.X+a.Y);
 const verdicts=s.locked?GKEYS.map(k=>Math.max(0,choices.indexOf(s.decisions[k]))).join(''):'';
 const body='AQ1-'+ID+'-'+(s.locked?'L':'B')+'-'+[0,8,16].map(i=>chunk.slice(i,i+8).join('')).join('.')+(s.locked?'-'+verdicts:'');
 return body+'-'+packCRC(new TextEncoder().encode(body)).toString(16).padStart(8,'0')
}
function parseCode(s){
 const raw=s.trim(),chunks=raw.split('-'),locked=chunks[2]==='L',body=raw.slice(0,-9);if(chunks[0]!=='AQ1'||chunks[1]!==ID||!['L','B'].includes(chunks[2])||raw.slice(-8)!==packCRC(new TextEncoder().encode(body)).toString(16).padStart(8,'0'))throw Error('短码不完整');
 const encoded=body.split('-').slice(3).join('-'),v=encoded.slice(0,74).replaceAll('.',''),data=empty();data.locked=locked;
 if(v.length!==72)throw Error('短码不完整');
 data.answers=DECK.map((_,i)=>{const z=v.slice(i*3,i*3+3);
  if(z==='---')return blank();
  if(z==='M00')return {...blank(),mode:'motion',motion:true};
  if(!/^[SsDd][1-5][1-5]$/.test(z))throw Error('短码格式不正确');
  return {mode:/[Ss]/.test(z[0])?'same':'diff',X:+z[1],Y:+z[2],motion:/[sd]/.test(z[0]),note:''}
 });
 if(locked){const votes=encoded.slice(75);if(!/^[0-3]{10}$/.test(votes))throw Error('短码缺决定');GKEYS.forEach((k,i)=>{if(+votes[i])data.decisions[k]=choices[+votes[i]]})}
 if(!okay(data)||code(data)!==raw)throw Error('短码错误');
 data.at=Math.max(0,data.answers.findIndex(a=>!complete(a)));return data
}
function copyBox(box,feedback){
 box.focus();box.select();box.setSelectionRange(0,box.value.length);
 const fallback=()=>{let ok=false;try{ok=document.execCommand('copy')}catch{}feedback.textContent=ok?'已复制':'已选中，请手动复制。'};
 if(navigator.clipboard?.writeText)navigator.clipboard.writeText(box.value).then(()=>feedback.textContent='已复制').catch(fallback);else fallback()
}
function backup(){
 let s='<p>已处理 '+count()+' / 24。评分不会上传。完整文件保留进度、备注和封卷状态。</p><div class="row"><button class="primary" data-save>导出完整评分</button>'+(state.locked?'<button id="csv">导出明细表</button>':'')+'</div><h3>发回评分</h3><p>可把评分文件发回对话，或复制下方短码。短码只保留已完成的选择，不含备注和未填完整的题。</p><textarea id="copytext" aria-label="评分短码" rows="3" readonly>'+code(state)+'</textarea><div class="row"><button id="copycode">复制短码</button><span id="feedback" aria-live="polite"></span></div>';
 if(!state.locked&&!conflict)s+='<h3>恢复进度</h3><p>选择本次的评分文件，或粘贴短码。确认后替换本页进度。</p><input type="file" accept=".json,application/json" aria-label="选择评分文件" id="restore"><textarea id="paste" aria-label="粘贴短码或评分内容" rows="2" placeholder="在这里粘贴评分短码"></textarea><div class="row"><button id="readcode">读取短码</button><span id="loadmsg" role="alert"></span></div>';
 if(conflict)s+='<p class="warn">其他窗口改动了记录，请导出本页再关闭其他窗口，刷新后恢复。</p>';s+='<details><summary>不能下载文件？复制完整记录</summary><textarea aria-label="完整评分文件内容" id="raw" readonly rows="5"></textarea><button id="copyraw">复制完整记录</button><span id="rawmessage"></span></details>';
 dialog('保存与恢复',s);
 content.querySelector('[data-save]').onclick=downloadFile;el('raw').value=wrap(state);
 el('copycode').onclick=()=>copyBox(el('copytext'),el('feedback'));
 el('copyraw').onclick=()=>copyBox(el('raw'),el('rawmessage'));
 if(state.locked){el('csv').onclick=asCsv;return}if(conflict)return;
 const tryData=async r=>{
  try{
   const raw=(await r).trim(), next=raw.startsWith('AQ1-')?parseCode(raw):parseFile(raw);
   if(state.locked||!modal.open||!el('loadmsg'))return;
   const n=next.answers.filter(complete).length,notes=next.answers.filter(a=>a.note).length;
   dialog('确认恢复','<p>导入内容有 '+n+' 道已完成的题和 '+notes+' 条备注。当前 '+count()+' 道已完成的题将被替换。'+(next.locked?'此为封卷记录，导入后将直接揭晓，不能修改初评。':'')+'</p><div class="row"><button id="cancel">取消</button><button data-save>备份本页</button><button class="primary" id="import">确认替换</button></div>');
   el('cancel').onclick=backup;content.querySelector('[data-save]').onclick=downloadFile;
   el('import').onclick=()=>{if(state.locked||conflict)return;state=next;index=state.at;failRead=false;persist();modal.close();if(state.locked)showResults();else go(index,true)}
  }catch{if(el('loadmsg'))el('loadmsg').textContent='文件或短码与题单不符，未修改记录。'}
 };
 el('restore').onchange=ev=>{const f=ev.target.files[0];if(f&&f.size<=150000)tryData(f.text());else if(f)el('loadmsg').textContent='请选本次评分文件。';ev.target.value=''};
 el('readcode').onclick=()=>tryData(el('paste').value)
}
el('data').onclick=backup;
function unlock(){
 if(!state.locked||count()!==N)return false;
 if(!keys){const data=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(KEYTEXT),c=>c.charCodeAt(0))));keys=data.deck;groupInfo=data.info}
 return true
}
function toResult(i){
 const a=state.answers[i],k=keys[i],r=k.target==='X'?'Y':'X';
 if(!complete(a)||a.mode==='motion')return '留待动态';
 if(!k.target)return '甲 '+a.X+' · 乙 '+a.Y;
 return '候选 '+a[k.target]+' · 参照 '+a[r]
}
function summary(i){
 const k=keys[i],a=state.answers[i];if(a.mode==='motion')return '静图难判断';
 if(k.kind!=='case'&&k.kind!=='repeat')return describe(a)+' · '+modes[a.mode];
 if(a.X===a.Y)return '同分 '+a.X+' · '+modes[a.mode];
 return toResult(i)
}
function family(k){return k.groups.map(g=>groupInfo[g].short).join('、')}
function identity(k){return k.kind==='same'?'同图对照':k.kind==='noise'?'同版重画':k.kind==='repeat'?'换序复看 · 原题 '+k.origin:family(k)}
function story(i){
 const key=keys[i],a=state.answers[i];
 if(key.kind==='same')return '两份原图的像素完全相同。记录你的当下判断，不据此改分。';
 if(key.kind==='noise')return '同一方案的两次输出。该次甲、乙的上传项分别为 '+key.uploads[0]+'、'+key.uploads[1]+'，只能用来感受重画波动，无法确定成因。';
 if(key.kind==='repeat'){
  const h=Number(key.origin)-1,b=state.answers[h],matched=a.mode!=='motion'&&b.mode!=='motion';
  return '把第 '+key.origin+' 题的原图对调再看。'+(matched?'原题'+toResult(h)+'。换序后'+toResult(i)+'。'+(a.X===b.Y&&a.Y===b.X&&a.mode===b.mode?'两次评分和差别判断一致。':'两次观感有变化，保留两次原始选择。'):'至少一次留待动态，不比较方向。')+'不重复计入候选。'
 }
 if(key.groups.length>1||key.groups.includes('GS'))return '这里把两侧 PNG 内容均相同的版本合为一题。'+(key.groups.includes('GS')?'玻璃组含 219 G、219 GS 和 221 GS。':'')+'同图不能推出同一个原因。';
 return groupInfo[key.groups[0]].after
}
function showResults(){
 if(!unlock())return;
 epoch++;ready=false;big(false);revoke();if(modal.open)modal.close();el('scene').replaceChildren();
 document.body.classList.add('unlocked');el('head').textContent='我的评审';el('overview').innerHTML='看总表<span id="cnt" hidden></span>';
 el('play').hidden=true;el('results').hidden=false;
 const cases=keys.map((k,i)=>i).filter(i=>keys[i].kind==='case');
 const tagged=keys.map((k,i)=>i).filter(i=>state.answers[i].motion);
 const jump=(i,s)=>'<button data-jump="'+i+'">'+stamp(i)+'　'+s+'</button>';
 const scored=cases.filter(i=>state.answers[i].mode!=='motion');
 const seen=cases.filter(i=>state.answers[i].mode==='same');
 let out='<div class="rtitle"><div><small>ARC07　/　01　·　已封卷</small><h1>你的画质评审</h1><p>18 对候选画面中，'+scored.length+' 对有分数，其中 '+seen.length+' 对没看出差别。其余 '+(cases.length-scored.length)+' 对暂不打分。</p></div><div class="row"><button id="saveResults" class="primary">导出评分与短码</button><button id="saveCsv">下载明细表</button></div></div>';
 out+='<p class="explain">你的初评已锁定。下方按设备列出候选与参照分数。点题号可以看原图、原始打分和差异位置。同一题会关联到多种方案，只算一次。你可以给每个方案选择下一步，这不会改动初评或自动启用任何方案。</p>';
 if(tagged.length)out+='<h3>你想看动态的题</h3><div class="badgeRow">'+tagged.map(i=>jump(i,keys[i].where+' · '+keys[i].period)).join('')+'</div><p class="explain">其中对照题只用于查明重画波动。若要排真实飞行，应另取同设备、同机位和相同天气的连续画面。</p>';
 for(const device of ['iPhone','Mac']){
  const ca=cases.filter(i=>keys[i].device===device);
  out+='<div class="unit"><h2>'+(device==='Mac'?'Mac 原型':'iPhone 实机')+'　'+ca.length+' 对</h2><p>'+(device==='Mac'?'只反映这些离线样本。':'仅限存档中的这些机位。')+' 题号相同的结果不可相加。</p></div><div class="resultGrid">';
  for(const g of GKEYS){
   const list=ca.filter(i=>keys[i].groups.includes(g));if(!list.length)continue;
   const inf=groupInfo[g];
   out+='<div class="resultRow"><div class="part"><h3>'+inf.short+'</h3><select data-decide="'+g+'" aria-label="'+inf.short+' 下一步">'+choices.map(v=>'<option '+(state.decisions[g]===v?'selected':'')+'>'+v+'</option>').join('')+'</select></div><p>'+inf.after+'</p><div class="badgeRow">'+list.map(i=>jump(i,keys[i].where+' · '+keys[i].period+'　'+toResult(i)+(keys[i].groups.length>1?' · 共图':''))).join('')+'</div></div>';
  }out+='</div>';
 }
 out+='<div class="unit"><h2>对照与复看</h2><p>不加入任何候选打分，也不替你修正分数。</p></div><div class="resultGrid">';
 for(const [i,k] of keys.entries())if(k.kind!=='case')out+='<div class="resultRow"><div class="part"><h3>'+k.id+'　'+identity(k)+'</h3>'+jump(i,'复看')+'</div><p>'+summary(i)+'。'+story(i)+'</p></div>';
 out+='</div><div class="unit"><h2>按题号复看</h2></div><div class="badgeRow">'+keys.map((k,i)=>jump(i,k.where+(state.answers[i].note?' · 有备注':''))).join('')+'</div>';
 out+='<div class="status"><span id="saveSummary"></span><span>仅供选片和后续研究。静图无法确认飞行中的闪烁、错位或遮挡变化。</span><button id="exportBottom">导出评分与短码</button></div>';
 el('results').innerHTML=out;status();bindJumps();el('saveResults').onclick=backup;el('exportBottom').onclick=backup;el('saveCsv').onclick=asCsv;
 for(const x of $$('[data-decide]'))x.onchange=()=>{state.decisions[x.dataset.decide]=x.value;persist();note(allowStore&&!conflict&&!failRead?'已记录你的选择':'已记在本页，请导出备份')};
 window.scrollTo(0,0)
}
function explain(i){
 if(!unlock())return;
 const k=keys[i],a=state.answers[i];
 let s='<small>'+k.device+'　·　'+k.period+'　·　'+k.where+'</small><h2>'+identity(k)+'</h2><p>Arc07　·　均衡档　·　城市飞行 '+k.mode+'<br>相机世界高度约 '+k.camera.toFixed(1)+' 米，'+k.camType+'。<br>航段取景时刻约 '+k.sourceShot+' 秒。<br>原图 '+k.w+' × '+k.h+'　·　归档 '+k.src+'</p>';
 s+='<div class="record"><strong>'+modes[a.mode]+(a.motion?' · 想看动态':'')+'</strong><p>甲　'+k.labels[0]+'　'+(a.X?a.X+' 分':'未评分')+'</p><p>乙　'+k.labels[1]+'　'+(a.Y?a.Y+' 分':'未评分')+'</p>'+(a.note?'<p>你的备注　'+esc(a.note)+'</p>':'')+'</div><p>'+story(i)+'</p>';
 s+='<p>'+(k.n?'两张原图有 '+k.n.toLocaleString('zh-CN')+' 个像素变化，单通道最大差 '+k.peak+' 级。左上角为原点，点「差异定位」看 ('+k.xy.join(', ')+') 附近的 6 倍原色局部。圈外也可能有变化。':'两图像素相同。')+'</p>';
 s+='<div class="row">'+k.raw.map((f,n)=>'<a target="_blank" rel="noopener" data-original="'+n+'">'+k.id+'-'+(n?'Y 乙':'X 甲')+' 原图</a>').join('')+'</div><p></p><div class="row"><button id="prevRec" '+(!i?'disabled':'')+'>上题</button><button id="nextRec" '+(i+1===N?'disabled':'')+'>下题</button><button id="sum" class="primary">回总表</button></div>';
 el('evidence').innerHTML=s;el('prevRec').onclick=()=>go(i-1);el('nextRec').onclick=()=>go(i+1);el('sum').onclick=showResults;
}
function asCsv(){
 if(!unlock())return;
 const lines=[['题号','设备','场景','时段','角色','关联方向','甲文件','乙文件','甲版本','乙版本','是否有差别','甲分','乙分','候选位','候选分','参照分','想看动态','备注','打算','所有变化像素','最大通道差']];
 for(const [i,k] of keys.entries()){
  const a=state.answers[i],use=k.kind==='case';
  lines.push([k.id,k.device,k.where,k.period,identity(k),family(k),...k.raw,...k.labels,modes[a.mode],a.X,a.Y,use?label[k.target]:'',use?a[k.target]:'',use?a[k.target==='X'?'Y':'X']:'',a.motion?'是':'否',a.note,use?k.groups.map(g=>groupInfo[g].short+' '+(state.decisions[g]||choices[0])).join(' / '):'',k.n,k.peak])
 }
 const field=x=>{const v=String(x??'');return '"'+(/^[\s]*[=+\-@\t\r]/.test(v)?"'":'')+v.replaceAll('"','""')+'"'};
 download('\uFEFF'+lines.map(r=>r.map(field).join(',')).join('\r\n'),'Arc07-quality.csv','text/csv;charset=utf-8')
}
if(state.locked)showResults();else go(index,true);

