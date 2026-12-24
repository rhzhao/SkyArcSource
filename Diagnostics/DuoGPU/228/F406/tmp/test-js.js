
'use strict';
const D=JSON.parse(document.getElementById('payload').textContent);
const el=id=>document.getElementById(id);
const fmt=(n,k=2)=>n===null||n===undefined||!Number.isFinite(n)?'—':Number(n).toFixed(k);
const dif=(n,k=2)=>n==null?'—':(n>0?'+':'')+fmt(n,k);
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const abs=p=>'file://'+D.root+'/'+p;
const pathLink=(p,t)=>'<a href="'+esc(abs(p))+'">'+esc(t)+'</a>';
const tag=(s,w=false)=>'<span class="tag'+(w?' amber':'')+'">'+esc(s)+'</span>';
const table=(heads,body)=>'<table><thead><tr>'+heads.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+body.map(row=>'<tr>'+row.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
const tabs=(id,options,select,run)=>{
  const wrap=el(id);wrap.replaceChildren();
  for(const [key,name] of options){
    const btn=document.createElement('button');btn.textContent=name;
    btn.setAttribute('aria-pressed',String(key===select));btn.addEventListener('click',()=>run(key));wrap.append(btn)
  }
};
const oldnames={A:'普通入口',F:'原 F',FB:'分支合并',FR:'拆出反射函数',FT:'固定材质入口',FH:'四类材质分流',FW:'同组材质分流',FC:'高度读取复用'};
let active=0,cut=1000,series='fps',sun=0,step=0,rightArm='FB',focus=16;
const repeats=D.blocks.map(x=>D.blocks.filter(z=>z.stage===x.stage).length);
const change=(x)=>'<span class="delta '+(x.better>0?'green':x.better<0?'warn':'')+'">'+dif(x.delta)+'</span>';
const write=(id,txt)=>el(id).textContent=txt;
const show=(id,txt)=>el(id).innerHTML=txt;
write('lead',D.lead);
show('summary',[tag(D.installs.length+' 次原位更新'),tag(D.blocks.length*4+' 趟入组实飞'),tag(D.photos.length+' 张原图'),tag('硬件光追 · 均衡'),tag(D.ordinary?'已回到 A':'分析中',!D.ordinary)].join(''));
function cards(){
show('cards',D.rounds.map(o=>{
    const index=D.blocks.findIndex(b=>b.stage===o.k),b=D.blocks[index],m=b.metrics['1000.fps'];
    return '<article class="box"><div class="kicker">R'+o.k+'　/　BUILD '+b.build+'</div><h3 class="subhead">'+esc(o.title)+'</h3><div class="big">'+dif(m.delta)+' <span class="unit">FPS</span></div><small>首个有效组 · '+b.new+' 对 '+b.ref+'，去首秒</small><p class="cardtext">'+esc(o.note)+'</p><button data-goto="'+index+'">看这一组 ↘</button></article>'
}).join(''));
for(const link of document.querySelectorAll('[data-goto]'))link.onclick=()=>{active=+link.dataset.goto;pick();el('flight').scrollIntoView()};
}
function pick(){
const b=D.blocks[active],q=b.metrics,v=k=>q[cut+'.'+k],z=k=>q['zones.'+k],r=b.ref,n=b.new;
tabs('trials',D.blocks.map((j,i)=>[i,'R'+j.stage+' · '+(repeats[i]>1?j.tag:j.new)]),active,i=>{active=i;pick()});
tabs('cuts',[[0,'全程'],[500,'0.5 秒后'],[1000,'1 秒后'],[2000,'2 秒后']],cut,c=>{cut=c;pick()});
write('flightname','Build '+b.build+'　'+b.order.join(' → '));
write('stats',(b.period?'晴黄昏':'白天')+' · 预滚 2 秒另计 · 正式 21 秒 · 同温 '+b.heat+' / 供电 '+b.battery);
const keys=[['实飞 FPS',v('fps')],['P95 帧时 / ms',v('p95_ms')],['P99 帧时 / ms',v('p99_ms')],['最慢完整一秒 / 帧',v('worst')],['最长帧 / ms',v('longest_ms')],['老城 FPS',z('town_fps')],['老城 GPU / ms',z('town_gpu')],['绿穹顶 GPU / ms',z('dome_equal')],['东岸 GPU / ms',z('east_equal')]];
show('metrics',table(['两趟均值',r===n?'首尾 '+r:r,r===n?'中间 '+n:n,'差值','改善率'],keys.map(([title,t])=>t?[title,fmt(t.ref),fmt(t.new),change(t),dif(t.relative,1)+'%']:[title,'—','—','—','—'])));
const route=z('town_gpu');
write('readout','差值按右列减左列。FPS 与最慢秒帧数越大越好，耗时越小越好。地标行使用独立固定时窗。本组老城 GPU 至少需省 '+fmt(b.gate)+' ms，再与同码波动比较。');
show('legend','<span><b class="swatch1"></b>'+esc(r===n?'首尾 '+r:r+' · '+oldnames[r])+'</span><span><b class="swatch2"></b>'+esc(r===n?'中间 '+n:n+' · '+oldnames[n])+'</span>');
show('records',table(['趟 / 方案','入窗帧','FPS','P99 / ms','最慢秒','老城 FPS','老城 GPU / ms','上传次数'],b.records.map((x,i)=>{
 const w=x.cuts.find(y=>y.cut_ms===cut);
 return [(i+1)+'　'+x.arm,w.frames,fmt(w.fps),fmt(w.p99_ms),w.worst+' 帧',fmt(x.town_fps),fmt(x.town_gpu),w.uploads]
})));
const total=(a,k)=>a.reduce((s,t)=>s+t[k],0),town=b.detail.filter(v=>v.zone==='town');
write('check','老城段 '+total(town,'overlap')+' / '+total(town,'pairs')+' 对相邻 GPU 命令时间区间重叠。帧率用实际显示回调计算，不能由 GPU 时长直接取倒数。');
show('stability','<p>组内空闲 '+b.gaps.map(z=>fmt(z,1)+' s').join('、')+'。'+esc(b.alerts.join('。')||'未见额外标尺告警')+'。标尺只作告警，不对成绩加减分。</p><p>老城上传次数依次为 '+town.map(v=>v.uploads).join(' / ')+'，对应计费字节 '+town.map(v=>v.bytes.toLocaleString('zh-CN')).join(' / ')+'。全航程的流送时刻可以变化。</p><p>前后两次 '+b.order[0]+' 的该航程 FPS 分别为 '+[b.records[0],b.records[3]].map(x=>fmt(x.cuts.find(y=>y.cut_ms===cut).fps)).join(' 与 ')+'。同条件差值很小时，单组不足以判定胜负。</p>');
plot();
}
function plot(){
 tabs('series',[['fps','上屏 FPS'],['gpu_ms','GPU 毫秒'],['uploads','上传次数']],series,v=>{series=v;plot()});
 const svg=el('profile'),b=D.blocks[active],x=b.timeline.left[series],y=b.timeline.right[series];
 const W=Math.floor(svg.clientWidth)||630,H=svg.clientHeight||270,u=W<500?29:42,r=W-16;
 const m=Math.max(...x,...y), step=Math.max(1,Math.ceil(m/4/(m>20?5:1))*(m>20?5:1)),top=step*4;
 const hx=t=>u+(r-u)*t/21,vy=n=>H-30-n/top*(H-54);
 svg.setAttribute('viewBox','0 0 '+W+' '+H);
 let svgstr='<rect x="'+hx(7.37)+'" width="'+(hx(9.60)-hx(7.37))+'" y="13" height="'+(H-40)+'" fill="var(--teal-bg)"/>';
 const text=(x,y,t,a='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+a+'">'+t+'</text>';
 for(let i=0;i<5;i++){
    let v=i*step;
    svgstr+='<path d="M'+u+' '+vy(v)+'H'+r+'" stroke="var(--line)"/>'+text(u-6,vy(v)+4,v,'end')
 }
 for(let i of (W<480?[0,5,10,15,21]:[0,3,6,9,12,15,18,21]))svgstr+=text(hx(i),H-7,i+'s');
 svgstr+=text(hx(8.485),12,'老城');
 for(const [a,col]of[[x,'--f'],[y,'--teal']]){
  const points=a.map((v,i)=>hx(.25+i*.5)+','+vy(v)).join(' ');
  svgstr+='<polyline stroke="var('+col+')" fill="none" stroke-width="2.3" stroke-linejoin="round" points="'+points+'"/>'
 }
 svgstr+='<line class="hover" x1="'+hx(focus*.5+.25)+'" x2="'+hx(focus*.5+.25)+'" y1="24" y2="'+vy(0)+'"/>';
 for(const [a,col]of[[x,'--f'],[y,'--teal']])svgstr+='<circle cx="'+hx(focus*.5+.25)+'" cy="'+vy(a[focus])+'" r="4" stroke="var(--paper)" stroke-width="1.5" fill="var('+col+')"/>';
 svg.innerHTML=svgstr;
 write('hint',fmt(focus*.5,1)+'–'+fmt(focus*.5+.5,1)+' 秒　'+b.ref+' '+fmt(x[focus])+'　'+b.new+' '+fmt(y[focus])+'　差 '+dif(y[focus]-x[focus]));
 svg.onpointermove=e=>{const k=Math.min(41,Math.max(0,Math.floor((e.clientX-svg.getBoundingClientRect().left-u)/(r-u)*42)));if(focus!==k){focus=k;plot()}};
 svg.onkeydown=e=>{if(['ArrowRight','ArrowLeft'].includes(e.key)){e.preventDefault();focus=Math.max(0,Math.min(41,focus+(e.key==='ArrowRight'?1:-1)));plot()}}
}
window.addEventListener('resize',plot);
function fixed(){
 tabs('sun',[[0,'白天'],[1,'晴黄昏']],sun,z=>{sun=z;fixed()});
 const items=D.fixed.filter(x=>x.period===sun);
 show('screen',table(['包 / 方案','F 老城','该方案老城','老城省时','穹顶省时','东岸省时','全程省时','画面与条件'],items.map(t=>{
   const s=t.valid?tag(t.equal_bytes+'/5 同图'):tag(t.different?t.different.toLocaleString('zh-CN')+' 像素差异':'仅核画面',true);
   return [t.build+'　'+t.arm,fmt(t.F_town_ms),fmt(t.new_town_ms),...['town','dome','east','route'].map(j=>{let n=t['saved_'+j+'_ms'];return '<span class="'+(!t.valid?'':n>0?'green':'warn')+'">'+dif(n)+'</span>'}),s]
 })));
 write('holds',D.holds[sun]);
}
const refs=D.photos.filter(x=>x.arm==='F');
function split(n){
 const i=Math.round(Math.max(0,Math.min(100,Number(n))));
 el('slider').value=i;el('stage').style.setProperty('--pc',i+'%')
}
function pictures(reset=false){
 const f=refs[step],all=D.photos.filter(p=>p.number===f.number),opts=all.filter(p=>p.arm!=='F');
 if(reset||!opts.some(p=>p.arm===rightArm))rightArm=(opts.find(p=>p.changed)||opts.find(p=>p.arm!=='A')||opts[0]).arm;
 const c=opts.find(p=>p.arm===rightArm);
 el('number').value=step;
 show('rightArm',opts.map(p=>'<option value="'+p.arm+'">'+p.arm+' · '+oldnames[p.arm]+'</option>').join(''));
 el('rightArm').value=c.arm;el('back').disabled=step===0;el('fwd').disabled=step===refs.length-1;
 write('right',c.arm);write('pin1',f.number+' · F');write('pin2',c.number+' · '+c.arm);
 write('sceneName',f.number+'　'+f.scene+'　·　'+(f.period?'晴黄昏':'白天')+' '+fmt(f.time,1)+' 秒');
 el('status').hidden=true;
 for(const [id,p] of [['s1',f],['s2',c]]){
  const img=el(id);img.alt=p.number+' '+p.scene+' '+p.arm+' 原图';
  img.onerror=()=>{el('status').hidden=false;write('status','不能读取原图。请将本页与 originals 留在同一目录，用本地浏览器打开。')};
  img.src='originals/'+p.file;
 }
 const spot=el('spot');spot.hidden=!c.changed;
 if(c.changed){spot.style.left=(100*(c.x+.5)/2853)+'%';spot.style.top=(100*(c.y+.5)/2007)+'%'}
 const pct=c.changed/(2853*2007)*100;
 show('imgmetrics','<p>'+tag(c.changed?c.changed.toLocaleString('zh-CN')+' 个像素不同':c.sha256===f.sha256?'原文件完全一致':'解码像素相同',!!c.changed)+'</p>');
 write('imgtext','Build '+c.build+'　·　Nora-0'+c.nora+'　·　2853 × 2007。'+(c.changed?'不同像素占 '+fmt(pct,5)+'%，最大单通道差 '+c.peak+' 级，位置 ('+c.x+', '+c.y+')。相差超过 1 级有 '+c.over1+' 个，超过 5 级有 '+c.over5+' 个。':'该机位与 F 画面一致。')+' 本组各图按 A、F、候选顺序列出。');
 show('imglinks',all.map(p=>'<a href="originals/'+p.file+'" target="_blank" rel="noopener" title="'+p.sha256+'">'+p.file+'</a>').join(''));
}
show('number',refs.map((p,i)=>'<option value="'+i+'">'+p.number+' · '+p.scene+' · '+(p.period?'昏':'日')+'</option>').join(''));
el('number').onchange=e=>{step=+e.target.value;pictures(true)};
el('rightArm').onchange=e=>{rightArm=e.target.value;pictures()};
for(const [id,k] of [['back',-1],['fwd',1]])el(id).onclick=()=>{step=Math.max(0,Math.min(refs.length-1,step+k));pictures(true)};
el('slider').oninput=e=>split(e.target.value);
const pane=el('stage');
function move(e){const rect=pane.getBoundingClientRect();split((e.clientX-rect.left)/rect.width*100)}
pane.onpointerdown=e=>{pane.setPointerCapture(e.pointerId);move(e)};
pane.onpointermove=e=>{if(pane.hasPointerCapture(e.pointerId))move(e)};
function staff(group='A'){
 tabs('teams',[['A','A · 材质'],['B','B · 并行'],['C','C · 数据'],['D','D · 几何'],['E','E–G · 验证']],group,staff);
 if(group==='E'){
  show('teamlist','<h3>交付流程</h3><p>原作者交稿 → F 组交叉审查 → 反馈回原作者 → 修改或撤回 → E 组冻结包与核对真机 → G 组三人盲审 → 去留裁定。</p><p>开发 12 岗中 4 岗由 Neon 承担。Astra 与 Opus 的稿件交由 Neon 审查，Neon 的稿件交由 Astra 审查。F 组的名称与测试方案 F 分开使用。</p><p>E1 主线程独占设备并检查安装、同图和飞行条件。E2 独立复算各个时间窗与实际呈现。G1 看几何与岸线，G2 看光照与倒影，G3 看机身与时序线索，三人独立核验乱序全图。</p><p class="links">'+pathLink('jobs/E2/report.md','E2 计量')+pathLink('plan.md','试验计划')+pathLink('reporting-criteria.md','停止条件')+'</p>'+D.rounds.map(o=>'<p class="links">'+['G1','G2','G3'].map(g=>pathLink('review/'+g+'/R'+o.k+'/report.md','R'+o.k+' · '+g)).join('')+'</p>').join(''));return
 }
 show('teamlist',D.team.filter(x=>x[0][0]===group).map(([id,role,author,route,principle,limit,file,initial,again],i)=>{
  const owner='jobs/'+id+'/',first='review/'+initial+'/report.md';
  return '<details '+(!i?'open':'')+'><summary>'+esc(id+'　'+role+'　·　'+author)+'　'+tag(route,route==='离线')+'</summary><p>'+esc(principle)+'</p><p>'+esc(limit)+'</p><p class="links">'+pathLink(owner+'report.md','初稿')+pathLink(first,'独立审查')+pathLink(owner+'reply/'+file,'作者回应')+(again?pathLink('review/'+again+'/report.md','复核'):'')+'</p></details>'
 }).join(''));
}
function receipts(){
 show('receipts',D.installs.map(d=>'<article><div class="kicker">BUILD '+d.build+'　/　'+esc(d.ver)+'</div><h3>'+d.old+' → '+d.build+'</h3><p>'+esc(d.at.slice(0,19).replace('T',' '))+' PST</p><small>iOS '+d.ios+' 库 · Mac '+d.mac+' 库<br>可执行摘要 '+esc(d.exe.slice(0,12))+'…</small><p class="links">'+pathLink('snapshots/b'+d.build+'/allow.json','审查登记')+pathLink('snapshots/b'+d.build+'/spec.json','冻结配方')+'</p></article>').join(''));
 show('method',D.method.map(m=>'<p>'+esc(m)+'</p>').join(''));
 show('files',D.files.map(([f,l])=>'<a href="'+esc(f)+'">'+esc(l)+'</a>').join(''));
}
cards();pick();fixed();pictures(true);staff();receipts();
