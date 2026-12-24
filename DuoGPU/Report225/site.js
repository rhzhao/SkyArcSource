'use strict';
const $=id=>document.getElementById(id), D=JSON.parse($('dataset').textContent),P=D.paths,app=$('app'), nav={home:'总览',flight:'实飞',image:'画面',team:'各组',chip:'芯片',sources:'档案'};
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),pad=n=>String(n).padStart(2,'0'),fmt=(n,k=3)=>Number.isFinite(n)?n.toFixed(k):'—',num=x=>Number(x).toLocaleString('en-US'),sign=(v,k=2)=>(v>0?'+':'')+fmt(v,k),avg=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:NaN;
const heading=(label,name,p)=>`<div class="hd"><div class="eyebrow">${label}</div><h1>${name}</h1><p class="lead">${p}</p></div>`;
const grid=(cols,rows)=>`<div class="tablebox"><table><thead><tr>${cols.map(a=>'<th>'+a+'</th>').join('')}</tr></thead><tbody>${rows.map(a=>'<tr>'+a.map(b=>'<td>'+b+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
const jump=(link,name)=>`<a class="jump" href="#${link}">${name} <span>↗</span></a>`,note=(s,w=false)=>`<div class="note gap ${w?'warn':''}">${s}</div>`,tag=(s,w=false)=>`<span class="${w?'pill':'tag'}">${s}</span>`;
const flow=steps=>`<div class="flow">${steps.map(x=>`<div class="step">${x}</div>`).join('')}</div>`;
const link=(file,t)=>`<a target="_blank" rel="noopener" href="file://${esc(encodeURI(file).replace(/#/g,'%23'))}">${esc(t)} ↗</a>`;
const doc=(p,t)=>D.titles[p]?`<button type="button" class="link" data-read="${esc(p)}">${esc(t||D.titles[p])} ↗</button>`:link(p,t||p.split('/').pop());
const photo=n=>D.photos[n-1],pic=(n,alt)=>`<figure><button data-photo="${n}" style="display:block;width:100%" aria-label="放大图 ${pad(n)}"><img loading="lazy" class="photo" src="${photo(n).src}" alt="${esc(photo(n).cap)}" width="1200" style="height:auto;aspect-ratio:2853/2007"></button><figcaption><span class="number">图 ${pad(n)}</span>${alt||photo(n).cap}</figcaption></figure>`;
const tabs=(key,opts,val)=>`<div class="tabs">${opts.map(([k,label])=>`<button data-key="${key}" data-value="${k}" aria-pressed="${String(k)===String(val)}">${label}</button>`).join('')}</div>`;
const opts=(xs,val)=>xs.map(([k,x])=>`<option value="${esc(k)}" ${String(val)===String(k)?'selected':''}>${esc(x)}</option>`).join('');
const team=id=>D.teams.find(t=>t.g===id),getRuns=ids=>D.runs.filter(x=>ids.split(' ').includes(x.block)),grade=(d,up=true)=>Math.abs(d)<1e-7?'':d>0===up?'good':'bad';
const mod=x=>x.replaceAll('gpt-6.3-astra','Astra 6.3').replaceAll('claude-opus-5-5','Opus 5.5').replaceAll('claude-fable-5-2','Fable 5.2').replaceAll('gemini-4-neon-high','Neon').replaceAll('gemini-4-neon','Neon');
const timeline=[
['01:59','从 218 冻结参照','固定同一台 Duo、Arc07 航线、晴天与两档画质。先写明同图、帧率和慢帧的要求，再安排候选。'],
['02:28','219 首次装机','全画拆段和第一版老城改写都出现超界点。A 多拍建立逐像素波动范围，改写撤回。'],
['03:03','220 核查原版波动','做同码顺序对照，修订摄图、库选择和收件。旧版玻璃证据不能直接转给新版。'],
['03:56','221 锁定同包比较','重做原版参考。建筑 V 和玻璃 GS 画质失败，停止性能飞行。老城 FS、F 通过重点画面比较。'],
['05:45','只保留老城 F 进入后续计时','建筑、玻璃两方向六位作者转做材质与流送支持。固定姿态定位主片元，正式飞行另判显示间隔。'],
['07:41','白天有改善，全程有回退','复测 balF1r 的慢帧恶化超过原版波动。黄昏停在深化组，原生档仅留下原版。保留整趟风险。'],
['09:13','调整复核与统计','Neon 配额耗尽后由 Astra 与 Opus 轮换。增加统一首秒截窗，并保留原始全程和半秒、两秒敏感性。'],
['09:49','222 转向冷建与画质','对八种编辑模式拍照，核对五类输入。两处地块误判为干地，修正后的站点只做了离线验证。'],
['10:33','07 完成 R31 静态交接','原始预算链仍有未计项，iOS 会回 A。此时没有 07 设备收益。后续获准编译后在隔离副本上改成有限范围首建。'],
['11:33','223 验证真实查表','单时段、固定世界、全幅首建。发现旧冲突图和诊断干扰。224 留在主机，修线程创建失败可能卡住的问题。'],
['11:49','225 装机','核对普通库与探针库，验证低预算、反向时段和注错。12:33 起开始计时。首组热变退出，重开有效组。'],
['14:23','停测并回到 A','14:23:12 记录停止，14:23:34 在已装的 0.10.33 Build 225 无参数重启。末组同码只收 3 趟。已核版本和运行进程，恢复后未另取 GPU 帧。']];
function home(){
return `<div class="hero"><img src="${photo(1).src}" alt="图 01 · 黄昏海城全景"><div><div class="kicker">iPhone Duo　/　2026.12.20</div><h1>飞行复盘</h1><p>老城材质让持续飞行更快，太阳查表在四种条件下都变慢。保留原版硬件光追 A。</p><a class="cta" href="#flight">看实飞对比 <span>→</span></a></div><button class="caption" data-photo="1">图 01　黄昏 · 海城全景　↗</button></div>
<div class="strip">
<a href="#flight"><div class="kicker">221　老城材质 F ↗</div><b class="big good">+5.5%</b><small>白天均衡 · 首秒后 23.218 → 24.494 FPS<br>复测全程慢帧变差，未启用。</small></a>
<a href="#flight/solar"><div class="kicker">225　太阳查表 S ↗</div><b class="big bad">4 组均慢</b><small>日昏两档 · 首秒后 FPS 下降 5.4%–7.2%<br>普通画面 122 对相同，方案已搁置。</small></a>
<a href="#image/15"><div class="kicker">221　画质筛选 ↗</div><b class="big">2 条封存</b><small>建筑裁剪与玻璃拆分出现画面差异。<br>没有拿变化后的画面跑性能排名。</small></a></div>
<div class="section row"><h2>沿航线看问题</h2><a href="#image">查看图像对照 →</a></div>
<div class="film gap">${['港铁 · 5.0 s','绿穹顶 · 8.8 s','湖心 · 14.3 s','东岸 · 16.8 s','越顶 · 18.3 s'].map((a,i)=>pic(i+2,a)).join('')}</div>
<p class="small gapSm">图 02–06 取自 225 的 A 路径。时刻为预定航线机位，拍照不参与计时。预滚 2 秒后，正式飞行 21 秒。</p>
<div class="section row"><h2>十二小时，留下了什么</h2><a href="#team">查 61 个岗位 →</a></div><div class="cards">${[
['team/F1','01','材质与着色','拆函数已出现大部分主片元省时。提前分类的额外贡献未定。'],
['chip','02','芯片上的预想与实测','查表能答约一半抽样，为什么整帧仍慢？哪些硬件数据根本没测到？'],
['team/CORE','03','动态世界','移楼后图像相符，却发现新址涉水。五类输入一致仍不能证明运行时更新。'],
['team/01','04','标尺与工具','快测、全测、取消和导出可用。地图八次拿不到有效稳定帧。'],
['team/03','05','未上机的方向','射线分组、降噪重建、地形、水体、机体与邻楼材质留下了哪些反例？'],
['sources','06','过程与原始记录','从 218 基准到 225 停测。查逐趟数据、版本、评审意见与作者答复。']
].map(([h,k,n,t])=>`<a class="gridlink" href="#${h}"><span class="num">${k}　↗</span><h3>${n}</h3><p>${t}</p></a>`).join('')}</div>
<section class="section panel"><h2>目标仍有距离</h2><p>城区平均目标 45 FPS，全程最慢一秒目标 30 帧。221 白天均衡确认组中，F 把老城从 16.082 提到 17.965 FPS，全程最低一秒平均只有 10 帧。这个局部改善值得保留，但不足以更换默认方案。</p>
<div class="gap">${jump('chip/next','下一轮取舍')}</div></section>
<details class="gap"><summary>展开完整时间线　01:59 – 14:23 · 洛杉矶时间</summary>${historyView()}</details>`}
const historyView=()=>`<div class="timeline gap">${timeline.map(([time,h,p])=>`<time>${time}</time><div><b>${h}</b><p class="small">${p}</p></div>`).join('')}</div>`;
const blocks=[...new Set(D.runs.map(r=>r.block))];
const sets=[
['白天确认','balF1 balF2'],['白天复测','balF1r'],['黄昏深化','fDr fDreverse'],['白天深化','fBreve fBr2'],['白天初筛','fB'],['黄昏初筛','fD']
],solars=[['白天均衡','d2'],['黄昏均衡','e1'],['白天原生','n1'],['黄昏原生','m1']],baselines=[['白天均衡','balB1 balB2'],['黄昏均衡','balD1r balD2'],['白天原生','natB1r natB2'],['黄昏原生','natD1 natD2'],['黄昏原生复测','natD1r natD2r']];
let state={cut:'1000',metric:'0',cohort:'0',pick:'balF1',launch:'0',chipDay:'0',mode:'all',idx:'all',search:'',year:'all',view:'all',pairs:'all',amplify:'32'};
const cname=['实际 FPS','P99 · ms','最慢秒 · 帧','P95 · ms','最长间隔 · ms','上传项','上传量 · MiB','窗口帧数','GPU 中位 · ms','首个慢秒起点 · s'];
const partnames=['港铁','老城','绿穹顶','湖心','东岸','越顶','离场'],times=['6.18–7.18','7.37–9.60','8.60–9.60','14.30–15.30','16.30–17.30','17.80–18.80','19.60–20.60'];
const value=(r,k,c=state.cut)=>k<0?r.seg[-1-k]:r.w[c][k]/(k===6?1048576:1);
const eqmean=(ids,k,role,c=state.cut)=>avg(getRuns(ids).filter(x=>x.letter===role||role==='*').map(x=>value(x,k,c)));
const meta=r=>[+r.p?'黄昏':'白天',+r.q===1?'均衡':'原生'].join('');
const labelcut=()=>state.cut==='0'?'正式全程':'从正式航程第 '+Number(state.cut)/1000+' 秒起';
function dual(label,desc,a,b,ceil,B,up=true,digits=3){
 let diff=b-a,cl=grade(diff,up);
 return `<div class="compare"><div><b>${label}</b><br><small>${desc}</small></div><div class="bars">${[a,b].map((v,i)=>`<div class="barline"><b>${i?B:'A'}</b><div class="rail"><div class="fill" style="width:${100*v/ceil}%;background:var(--${i?(cl==='bad'?'red':'b'):'a'})"></div></div><span>${fmt(v,digits)}</span></div>`).join('')}</div><div class="delta ${cl}"><b>${sign(diff,digits)}</b><br><small>${sign(diff/a*100,1)}%</small></div></div>`
}
function comparisons(list,B){
 const i=+state.metric,up=[0,2].includes(i);
 let ceil=Math.max(...list.flatMap(([name,id])=>['A','B'].map(t=>eqmean(id,i,t))))*1.03;
 return `<div class="row"><h2>${cname[i]} <small>${up?'越高越好':'越低越好'}</small></h2>${tabs('metric',[0,1,2,3,4].map(x=>[x,cname[x].split(' ·')[0]]),i)}</div><p class="small gapSm">${labelcut()}　·　A 原版　/　${B} ${B==='F'?'材质':'太阳查表'}　·　差值按 ${B} − A，条形从零起。</p>${list.map(([name,id])=>dual(name,id,eqmean(id,i,'A'),eqmean(id,i,'B'),ceil,B,up,i===2?2:3)).join('')}`
}
function noiseTable(list){
 let k=+state.metric;
 return grid(['四趟组','顺序','A','F','F − A','同码波动 N','方向'],list.flatMap(([_,id])=>id.split(' ')).map(g=>{
 let a=eqmean(g,k,'A'),b=eqmean(g,k,'B'),d=b-a,cl=grade(d,[0,2].includes(k)),n=D.noise[g]?.[state.cut]?.[D.metrics[k]]?.[0],over=Number.isFinite(n)&&Math.abs(d)>n;
 return [`<a href="#flight/log/${g}">${g}</a>`,getRuns(g)[0].order,fmt(a),fmt(b),sign(d,3),fmt(n),over?`<b class="${cl}">${cl==='good'?'超过波动 · 改善':'超过波动 · 退化'}</b>`:Number.isFinite(n)?'波动内':'未定']
 }))
}
function segments(id,B){
 return grid(['固定区间','航程秒','A · FPS',B+' · FPS','变化'],partnames.map((name,i)=>{
 let a=eqmean(id,-1-i,'A'),b=eqmean(id,-1-i,'B');return [name,times[i],fmt(a),fmt(b),`<b class="${grade(b-a)}">${sign(b-a,3)}</b>`]
 }))
}
const switches=()=>`<div class="row gap"><b>保留窗口</b>${tabs('cut',[[0,'全程'],[500,'≥ 0.5 秒'],[1000,'≥ 1 秒'],[2000,'≥ 2 秒']],state.cut)}</div>`;
function flight(sub){
 let modes=[['f','221 老城材质'],['solar','225 太阳查表'],['base','221 原版两档'],['log','逐趟与帧时']];
 return heading('02　 /　 DEVICE','实飞对比','看实际显示速度，也看最卡的一秒。A 仅代表同一包、同一组里的原版，不能直接比较 221 和 225 的绝对值。')+`<div class="tabs">${modes.map(([key,name])=>`<a class="${key===sub?'sel':''}" href="#flight/${key}">${name}</a>`).join('')}</div>${switches()}<div class="gap" id="flightBody">${flightBody(sub)}</div>`+method()
}
function flightBody(sub){
 if(sub==='log')return logView();
 if(sub==='base')return `<section class="panel"><h2>原版同码 · ${labelcut()}</h2><p>每行八趟全是 A，两个位置角色都运行原码。以下为各趟均值。原生 F 缺测，原版复测单列。</p>${grid(['画质与时段','FPS','P99 ms','最低整秒','老城 FPS','东岸 FPS','上传 MiB'],baselines.map(([label,g])=>[label,...[0,1,2,-2,-5,6].map(k=>fmt(eqmean(g,k,'*')))]))}
 ${note('黄昏原生两批的老城均速从 9.736 降到 8.149 FPS。相同热级不能保证相同执行速度。原生 39 个目标窗共缺 56 个百毫秒箱，保留缺测，不补点。')}</section><div class="gap">${jump('chip/tiers','两档的 GPU 分解')}</div>`;
 let solar=sub==='solar',list=solar?solars:sets,b=solar?'S':'F',idx=+state.cohort<list.length?+state.cohort:0,id=list[idx][1];
 return `<section class="panel">${comparisons(list,b)}
 ${note(solar?'每种条件只有一组完整 A–S–S–A，热级 1、供电码 3。四组方向足以支持停用，没有完整反序和复核轮次来估计长期损失。':'均衡档。白天确认和黄昏深化各有两种顺序、每臂四趟，白天复测独立保留。白天、黄昏和不同阶段不合并。')}</section>
 <div class="panel gap"><div class="row"><h2>同一航程的七个地段</h2><select aria-label="选择实飞组" id="cohort">${opts(list.map(([x],i)=>[i,x]),idx)}</select></div>
 <p class="small gapSm">${id}　·　地段起点均晚于 2 秒，不随截窗变化。老城和穹顶重叠，不能相加。</p>${segments(id,b)}
 <div class="flex gap">${jump('flight/log/'+id.split(' ')[0],'看这组的逐帧记录')}${jump(solar?'image/23':'image/9','看对应画面')}</div></div>
 ${solar?solarControls():`<section class="panel gap"><h2>改善超过了原版自身的波动吗？</h2><p>当前指标为 ${cname[+state.metric]}，${labelcut()}。N 是同阶段 A/A 正反顺序的最大绝对差。它只描述样本内波动，不代表置信区间。</p>${noiseTable(list)}
 <details><summary>展开各组同码来源</summary>${list.map(([,ids])=>ids.split(' ').map(g=>`<p>${g}　→　${esc(D.noise[g]?.[state.cut]?.fps?.[1]||'无')}</p>`).join('')).join('')}</details>
 ${note('白天三组截首秒后都更快，但最慢秒只多 0.5–1 帧，未越过 1.5 帧波动。复测 balF1r 全程 P99 从 92.716 增至 95.320 ms，恶化 2.604 ms，超过 N = 1.749。黄昏 fDr 全程最慢秒少 2 帧，波动只有 0.5 帧。两处都保留原结论。',true)}
 <p class="gap">三组白天达到或超过单趟 P99 的 65 个间隔，61 个落在首秒，65 个末帧全有上传。慢帧与上传时间相遇，只能帮助定位，尚不能认定由上传引起。</p><p>前段 124 趟可比实飞中，有 115 趟的首个最低秒从前半秒开始，但只有 98 趟的所有并列最低秒都在这里起步。即使从第 2 秒才找最慢一秒，124 趟仍全部低于 30 帧。</p></section>`}`
}
function solarControls(){
 const i=+state.metric;
 return `<section class="panel gap"><h2>同码对照不够完整</h2><p>下表四个位置都执行 A，按 BAAB 的两个位置角色拆分。${cname[i]} 的单序绝对差仅作参考。热变 d1 中止，末组 m2 停在第三趟，均不补齐。</p>
 ${grid(['组','趟数','供电码','A 位','B 位','绝对差','可比性'],['d3','e2','n2','m2'].map((g,i2)=>{
 let x=getRuns(g),a=eqmean(g,i,'A'),b=eqmean(g,i,'B'),f=v=>x.length===4?fmt(v):'—';return [g,x.length,x[0].power,f(a),f(b),f(Math.abs(a-b)),['同电，仅一序','供电不同','供电不同','缺一趟'][i2]]
 }))}${note('d1 第二趟在 20.72322 秒转为热级 2，整组退出。d2 重新开始前冷却 240 秒，之后间隔 180 秒。各组保留负载标尺告警，不校正或折算 FPS。缺反序不能判优，也无需继续试到出现正数。',true)}</section>`
}
function method(){return `<details class="gap"><summary>口径、排除项与原表</summary>
<p>同一台有线 iPhone Duo，iOS 27.3（24C69），Arc07、57% 油门、收轮、天气 0。固定路线预滚 2 秒，正式 21 秒。相邻上屏时刻两端都在保留窗内才计入。FPS = 间隔数 ÷ 首末呈现时差。P99 使用逐趟上屏间隔线性百分位。每个完整的 (t, t+1 秒] 取实际显示帧数，最低值是最慢一秒。先逐趟计算再等权平均。</p>
<p>ABBA 或 BAAB 表示位置。A 是本组原路径，B 在材质试验为 F，在查表试验为 S，在同码组仍为 A。前阶段 139 趟中 6 趟热变，34 个完整组有 3 个热级不齐，另一个组仅 3 趟，最终 31 个可比组共 124 趟。34 个完整组都出现过标尺告警。后阶段 33 趟中 16 趟进入四组候选比较，其余是 15 趟同码和 2 趟热变中止组。</p>
<p>同一秒 GPU 定位分十个百毫秒箱，箱内取中位数，再对十箱取中位数。缺任一箱就留空。GPU 命令会重叠，不能取倒数当上屏 FPS。对照阈值取 0.50 ms、原耗时 3% 和同码波动三者最大值。性能目标是城区 45 FPS、全程最慢整秒 30 帧。截窗后仍有上传，不能推断资产全驻留。</p>
<div class="tools">${doc(P.R+'slow/README.md','并列最低秒')}${doc(P.R+'measurement.md','前阶段方法')}${doc(P.R+'steady/README.md','截窗复算')}${doc(P.L+'protocol.md','后阶段方法')}</div></details>`}

function logView(){
 let rs=getRuns(state.pick),a=rs[0],r=rs[+state.launch]||a;
 return `<div class="panel"><div class="row"><h2>逐趟原始记录</h2><select id="pick" aria-label="飞行组">${opts(blocks.map(k=>{let r=getRuns(k)[0];return [k,r.build+' · '+k+' / '+meta(r)+' '+(r.ok?'':' ×')]}),state.pick)}</select></div>
 <p class="gapSm">${a.build}　·　${meta(a)}　·　${a.order}　·　${a.candidate==='A'?'同码 A/A':'候选 '+a.candidate}　·　${labelcut()}</p>
 ${!a.ok?note('排除本组。'+(a.issue.includes('thermal')?'组内温度变化':a.issue==='INCOMPLETE'?'仅收到三趟':a.issue)+'，逐趟数值仅作记录。',true):''}
 ${grid(['趟次','位置 / 实际','热 / 电','FPS','P99 ms','最低秒','上传数','上传 MiB','进程峰 MiB'],rs.map((x,i)=>[`<button class="link" data-key="launch" data-value="${i}">${i===+state.launch?'●':'○'} 第 ${x.slot} 趟</button>`,x.letter+' / '+x.arm,x.heat+' / '+x.power,...[0,1,2,5,6].map(k=>fmt(value(x,k),k===2||k===5?0:3)),fmt(x.peak/1048576,1)]))}
 <div class="row gap"><b>第 ${r.slot} 趟 · 相邻上屏间隔</b><small>蓝线为间隔，橙点表示末帧有上传</small></div><canvas id="trace" class="chart" role="img" aria-label="按实际帧序绘制的上屏间隔"></canvas>
 <label class="small" for="frame" id="tip"></label><input type="range" aria-label="定位相邻间隔" id="frame" min="0" value="0" max="1">
 <div class="note gap" style="overflow-wrap:anywhere">${esc(r.run)} · 实际来源 ${esc(r.lib)} · 库摘要 ${r.source.slice(0,12)}<br>预滚 ${r.preroll} 帧，正式 ${r.w['0'][7]} 帧。${labelcut()}共 ${r.w[state.cut][7]} 帧，最长间隔 ${fmt(value(r,4))} ms，最慢秒首个起点约 ${fmt(value(r,9))} 秒。${r.scene?`场景构建 ${fmt(r.scene,1)} ms。${r.construction?'其中建表 '+fmt(r.construction,1)+' ms。':''}`:''}${link(r.link,'逐帧原表')}</div>
 <p class="small gapSm">进程峰值按整次启动记录。拖动滑块核对每对上屏间隔，横轴按航程时间。上传与长间隔重合不等于因果。</p></div>`
}
function initTrace(){
 let r=getRuns(state.pick)[+state.launch]||getRuns(state.pick)[0],f=$('frame'),c=$('trace'),w=r.w[state.cut],xs=r.trace.slice(r.trace.length-w[7]+1);
 f.max=xs.length-1;const high=Math.max(...xs.map(a=>a[1])); f.value=xs.findIndex(x=>x[1]===high);
 f.oninput=()=>{
 let W=c.clientWidth,H=228,ctx=c.getContext('2d'),i=+f.value,q=xs[i];c.width=W*2;c.height=H*2;ctx.scale(2,2);ctx.font='11px system-ui';let top=Math.ceil(w[4]/20)*20,X=t=>37+(W-54)*(t-Number(state.cut))/(21000-Number(state.cut)),Y=v=>H-28-(H-53)*v/top;
 for(let j=0;j<=4;j++){let v=j*top/4;ctx.fillStyle='#526772';ctx.fillText(v,5,Y(v)+4);ctx.fillRect(34,Y(v),W-47,.3)}
 ctx.fillText('ms',5,12);for(let j=3;j<=21;j+=3)ctx.fillText(j+'s',X(j*1000)-10,H-8);
 ctx.strokeStyle='#206888';ctx.lineWidth=1.2;ctx.beginPath();xs.forEach(([t,v])=>ctx.lineTo(X(t),Y(v/100)));ctx.stroke();
 ctx.fillStyle='#cf622d';for(let [t,v,u] of xs)if(u){ctx.beginPath();ctx.arc(X(t),Y(v/100),2.5,0,7);ctx.fill()}
 ctx.fillStyle='#092f29';ctx.fillRect(X(q[0]),12,1,H-39);ctx.beginPath();ctx.arc(X(q[0]),Y(q[1]/100),4,0,7);ctx.fill();
 $('tip').textContent=`第 ${i+1} / ${xs.length} 个间隔　末帧 ${fmt(q[0]/1000)} s　间隔 ${fmt(q[1]/100,2)} ms　上传 ${q[2]} 项`
 };f.oninput();c.onclick=e=>{let t=Number(state.cut)+(21000-Number(state.cut))*(e.offsetX-37)/(c.clientWidth-54),i=xs.findIndex(x=>x[0]>=t);f.value=i<0?f.max:i;f.oninput()}
}
function imagePage(id){
 let x=D.pairs.find(q=>q.i===+id)||D.pairs[4];
 return heading('03　 /　 FRAME CHECK','逐帧对照','拖动分界线看两张画面。黄色方框对应下方放大区，局部像素直接取自原图。')+
 `<div class="tabs">${D.pairs.map(o=>`<a class="${x.i===o.i?'sel':''}" href="#image/${o.i}">${pad(o.i)}　${o.tag}</a>`).join('')}</div>
 <div class="split gap"><div><div class="blend" id="blend">
 ${[0,1].map(k=>`<img draggable="false" id="im${k}" src="${photo(x.i+k).src}" alt="图 ${pad(x.i+k)} ${photo(x.i+k).cap}">`).join('')}
 <div id="divider"></div><span id="target" style="left:${x.x0/x.w*100}%;top:${x.y0/x.h*100}%;width:${120/x.w*100}%;height:${80/x.h*100}%"></span>
 <b style="left:10px">图 ${pad(x.i)}　A</b><b style="right:10px">图 ${pad(x.i+1)}　${x.name}</b></div>
 <input type="range" id="scrub" min="0" max="100" value="50" aria-label="左右对照比例"><div class="row small"><button data-photo="${x.i}">图 ${pad(x.i)}　${photo(x.i).cap} ↗</button><button data-photo="${x.i+1}">图 ${pad(x.i+1)}　${photo(x.i+1).cap} ↗</button></div></div>
 <div class="panel">${tag(x.kind==='场景'?'有意改变场景':x.kind==='控制'?'同图样本':x.kind==='诊断'?'隔离诊断':'保留异常',x.delta>0)}<h2 class="gap">${x.title}</h2><p>${x.txt}</p><div class="sep"></div><div class="row"><div><small>不同像素</small><b class="big" style="font-size:29px">${num(x.delta)}</b></div><div><small>最大通道差</small><b class="big" style="font-size:29px">${x.peak} / 255</b></div></div>
 <p class="small gap">${x.w} × ${x.h} · ${x.peak?'峰值':'参考'}坐标 (${x.x}, ${x.y})<br>像素数量按这一对源 PNG 的 RGB 直接比较。概览图经过压缩，不用于计数。</p></div></div>
 <div class="section"><div class="row"><h2>原始像素放大</h2><label class="small">差值增益　<select id="amplify">${opts([1,8,32,128].map(n=>[n,n+' ×']),state.amplify)}</select></label></div>
 <div class="zoom gap">${['图 '+pad(x.i)+' · A','图 '+pad(x.i+1)+' · '+x.name,'绝对色差 · 放大上限 255'].map((t,i)=>`<figure><canvas id="c${i}" width="120" height="80" class="crop" aria-label="${t}"></canvas><figcaption>${t}</figcaption></figure>`).join('')}</div>
 <p class="small gapSm">左上角 (${x.x0}, ${x.y0})，每块 120 × 80 原始像素。纯黑代表 RGB 相等。放大只用于找差异，不能按放大后的颜色判断人眼可见程度。</p></div>
 <div class="cols gap"><section class="panel"><h3>为什么单张相减与超界数不一样？</h3><p>先对多拍 A 的同一像素逐通道求最小和最大值，超出范围才是新增差点。221 的 Nora-05 即使同码重复也有日间 32 点、黄昏 66 点波动，峰差 3。不能把这种本底波动算成 F 的新增问题。</p>${grid(['221 对照','白天超界','黄昏超界'],[['VS 全画','0','0'],['V 画外裁剪','1,686','991'],['GS 玻璃拆分','2,067','804'],['FS / F','0','0']])}
 <small>V 对照固定机位，GS 对照航线五站，不按差点多少互相排名。</small></section>
 <section class="panel"><h3>盲审中的 61 组差异来自哪里？</h3><p>223–225 共 278 对，217 对同图。60 对比较了探针库和普通库，另 1 对是 223 的第 101 号旧冲突。两侧换序和重复去除后剩 29 对不同内容。</p><p>225 的普通 A/S 同图共 122 对，其中固定 28、等待流送 68、正常流送 26。按同一采集方法去重是 118，跨方法再去重是 108 个机位条件。没有覆盖每一帧、天气切换或运行中的拆楼。</p><div class="gap">${doc(P.L+'images.md','查看揭盲与注错说明')}</div></section></div>
 <div class="gap flex">${jump('sources/blind','逐号查 278 对')}${jump('sources/gallery','57 张配图')}${jump('sources/still','对比早期 90 组静帧')}${jump('team/CORE','拆楼与移动的原理')}</div>`
}
function initImage(id){
 const x=D.pairs.find(q=>q.i===+id)||D.pairs[4],s=$('scrub'),box=$('blend');
 s.oninput=()=>{$('im1').style.clipPath='inset(0 0 0 '+s.value+'%)';$('divider').style.left=s.value+'%'};s.oninput();
 const move=e=>{let rect=box.getBoundingClientRect();s.value=(e.clientX-rect.left)/rect.width*100;s.oninput()};
 box.onpointerdown=e=>{box.setPointerCapture(e.pointerId);move(e)};box.onpointermove=e=>{if(box.hasPointerCapture(e.pointerId))move(e)};
 const [a,b]=x.region.map(v=>Uint8Array.from(atob(v),c=>c.charCodeAt(0)));
 function paint(){
 for(let n=0;n<3;n++){let ctx=$('c'+n).getContext('2d'),map=ctx.createImageData(120,80);for(let j=0;j<9600;j++){
 for(let k=0;k<3;k++){let t=j*3+k;map.data[j*4+k]=n===2?Math.abs(a[t]-b[t])*Number(state.amplify):(n?b[t]:a[t])}map.data[j*4+3]=255}ctx.putImageData(map,0,0)}
 }
 $('amplify').onchange=e=>{state.amplify=e.target.value;paint()};paint()
}

function countJobs(j){return j.filter(x=>x.status==='completed').reduce((a,x)=>a+Number(x.duration_seconds),0)/3600}
function teamView(group){
 let t=team(group)||team('F1'),g=t.g,fr=D.final.find(a=>a.track===g),hist=D.iterations.filter(r=>r.track===g),jobs=D.jobs.filter(j=>j.track===g),foot=fr?fr.paths.split('|'):[];
 return heading('04　 /　 RESEARCH','各组研究','13 个专项，另有三组画面盲审。按工作内容归类，保留原岗位编号。实测只属于当时装机的版本。')+
 `<div class="deck"><aside>${[['完整材质',['F1','F2','F3','F4','F5','F6']],['渲染算法',['05','02','03','07']],['基础设施与验收',['CORE','01','MSL','Q']]].map(([label,ids])=>`<label>${label}</label>${ids.map(k=>`<a href="#team/${k}" class="${g===k?'sel':''}"><span class="num">${k}</span>${team(k).name}</a>`).join('')}`).join('')}</aside><article><div class="mobile"><select id="dept" aria-label="选择专项">${opts(D.teams.map(z=>[z.g,z.g+'　'+z.name]),g)}</select></div>
 <div class="row gapSm"><span class="eyebrow">${g}　/　${fr?fr.round:'五批 + 07 复核'}</span>${tag(t.verdict,g!=='F1')}</div><h2>${t.name}</h2>
 <div class="cols"><div><h3>${t.summary}</h3><p class="bodycopy">${t.intro}</p>${t.pair?`<div class="gap">${jump('image/'+t.pair,'看图像对照')}</div>`:''}</div>${pic(t.pic)}</div>
 ${flow(t.steps)}
 <div class="small">流程为原理示意。图像用于定位场景，未上机的分支没有效果图。</div>
 <section class="section"><h2>各岗位怎么做</h2>${t.roles.map(([k,name,plan,outcome])=>{
 let j=jobs.filter(z=>z.owner===k),f=foot.find(p=>p.includes('/'+k+'/'))||[...hist].reverse().map(z=>z.code_review===k?z.N_path:z.J_path).filter(Boolean).map(p=>P.D+p)[0]||D.extra[k],models=[...new Set(j.map(x=>mod(x.executedModel)))].join(' · ');
 return `<div class="role"><div class="num">${k}</div><div><h3>${name}</h3><p>${plan}</p><p><b>结果　</b>${outcome}</p><div class="row gapSm small"><span>${models}　·　前段 ${j.length} 次运行</span>${f?doc(f,foot.includes(f)?'原作者终稿':g==='Q'?'后段盲审':'最近已交意见'):''}</div></div></div>`}).join('')}</section>
 ${extraTeam(g)}
 ${D.impact.some(x=>!x.batch&&x.owner.includes(g))?`<div class="gap">${jump('sources/impact','动态场景中的关联影响')}</div>`:''}
 <section class="section"><h2>${g==='Q'?'各批意见':'逐轮决定'}</h2>
 <p class="small">前段登记 ${jobs.length} 次任务运行，完成项累计 ${fmt(countJobs(jobs),1)} 小时。并行执行，含审查，不是实际经过时间。${fr?`${hist.length} 个冻结点，${hist.filter(r=>r.review_state==='双稿回传，答复齐').length} 轮双稿回传且作者答齐。`:''}</p>
 ${fr?rounds(hist):D.qdocs.map(p=>`<div class="gapSm">${doc(p,p.split('/').slice(-3,-1).join(' · ')+'　'+D.titles[p].slice(0,42))}</div>`).join('')}</section>
 <div class="gap">${jump('sources/cases','查候选去留')}</div></article></div>`
}
function rounds(rs){return rs.map(r=>`<details><summary>${r.track} / ${r.round}　<small>${r.frozen_pst.slice(11,16)}　${r.review_state}</small></summary>
 <p>${esc(r.disposition||'没有两份独立复审闭合记录，不能认作通过。')}</p>
 <div class="small" style="overflow-wrap:anywhere">${r.authors.replaceAll('|',' · ')}　/　${r.manifest.slice(0,15)}</div>
 <div class="tools small gapSm">${r.N_path?doc(P.D+r.N_path,r.code_review+' '+mod(r.N_models)):''}${r.J_path?doc(P.D+r.J_path,r.ideas+' '+mod(r.J_models)):''}${r.decision?doc(P.D+r.decision,'主裁定'):''}${link(P.D+r.snapshot,'输入清单')}</div>
 <div class="tools gapSm small">${r.replies.split('|').filter(Boolean).map(p=>doc(P.D+p,p.split('/').slice(-3,-1).join(' ')+' 答复')).join('')}</div></details>`).join('')}
function extraTeam(g){
 if(g==='05')return `<section class="panel gap"><h2>零个获胜样本，为什么还会变图？</h2>
 <p>VO 每趟旁路检查了 690 帧、4,947,864 个分段。302,665 个提议省掉的分段没有观测到获胜样本。在港铁的 30 帧里，可以考虑省去的三角形占 10.16%。这个比例不能当成节省的帧时。</p>
 <div class="gap cols">${pic(15)}${pic(16)}</div>
 ${grid(['实裁 V','变动像素','最大通道差','峰值坐标'],[['白天 07','470','68','2443, 1341'],['黄昏 21','356','74','2443, 1341']])}
 <p>这两张的变化位置有 284 个重合。两时段 28 张里有 7 张变化，合计 2,677 个差点，其中 100 个峰差大于 8。原先已知的两簇港铁差异没有重现。离线相机重建把差点定位到保留的玻璃段，单独缩短绘制尾部也能复现变化。硬件层的原因仍然未知。旁路保持绘制范围，实裁会改变绘制起点和范围，需分别排查图元起点、等深顺序与邻近像素导数。</p>
 <div class="tools gap">${jump('image/15','定位最大差异')}${doc(P.D+'jobs/05/Stop221/C04/report.md','保留段调查')}${doc(P.D+'reviews/measure/edge-stop-221.md','原始停止记录')}</div></section>`;
 if(g==='02')return `<section class="panel gap"><h2>命中一致，颜色却变了</h2>
 <p>日昏各核过东岸 30 个连续姿态，每个时段都有 4,700,843 个有效胜者。类别、编号、材质、距离四项都没有新增差异。以第 565 个姿态为例，两个时段的计数相同。</p>
 ${grid(['总发射点','未命中','城市胜出','地形胜出'],[['165,891','1,820','70,666','93,405']])}
 <div class="gap cols">${pic(17)}${pic(18)}</div>
 <p>比对伴随颜色图，白天有 1,488 个像素超出原版五拍范围，黄昏有 531 个。诊断版本与颜色版本相互独立，内部网格和显示像素也没有逐一绑定。仅凭这些计数无法把每处变色归给玻璃或求交顺序。完整 34 姿态还因越顶机位流送输入不一致，各时段只有 33 个可比。</p>
 <div class="tools gap">${doc(P.D+'reviews/measure/east-221.md','东岸命中明细')}${doc(P.D+'reviews/measure/glass-stop-221.md','原始停止记录')}</div></section>`;
 if(g==='CORE')return `<section class="section panel"><h2>追踪一栋楼的去向</h2><p>K06-340 由 1,626 条结构面、3,245 个三角形、6,497 个顶点和一个壳组成。删除后旧址盒里仍有 8 个背景三角形。要求该区域强行归零反而会误判。</p>
 ${grid(['独立核对','记录数','删除时检查'],[['主图','384','−3,245 个三角形'],['镜像','256','−3,245 个三角形'],['投影','256','−3,245 个三角形'],['光追加速结构','640','移动档 −843 个三角形'],['材质','224','换色分主体与壳']])}
 <p>1,760 条计数与摘要相符。八模式 × 两时段 × 两个实现 × 六个机位。96 对同模式 A/F、72 对恢复图片都相同。另有 96 对有意编辑，两臂两时段各 24 对中有 21 对变化。28 项综合裁定仍全部不完整。</p>
 <div class="sep"></div><h3>错在地基，而非楼的位置公式</h3><p>近址平移 (+60,+25) 米，两个角低于水面 0.955 与 1.153 米，中心只高出 0.342 米。远址 (+400,−300) 米的五点都在水下 9 米。测绘高程和真实接触面不同。换用接触面后，原址合格，两个新址失败。重选的两处仅通过八包 CPU 冷建。</p>
 ${note('运行时编辑还要检查新旧区域与扫过区、画外投影者、水面与玻璃、主图、反射、间接光、真实命中 ID、旧资源回收和故障回滚。冷建不能证明发布原子性。')}
 <div class="tools gap">${jump('image/35','查看黄昏长影')}${jump('sources/impact','逐对象查影响范围')}${doc(P.R+'quality/closing.md','冷建调查')}</div></section>`;
 if(g==='01')return `<section class="section panel"><h2>标尺确实测了什么</h2><div class="cols">${pic(40)}${pic(41)}</div>${grid(['模式','有效样本','提交 / 完成','结果'],[['快测','48','134 / 134','有告警'],['全测','200','389 / 389','有告警'],['故意写错','0','7 / 7','如期拒收'],['取消','0','7 / 7','恢复 A']])}<p>全测 26 项，六种普通硬件求交各发出 262,144 条射线，命中均为 131,072。全应用 Metal 分配增加约 133.3 MiB，结束后回到 1,596,817,408 B。无参数与显式 A 的八趟回读一致，不能证明把标尺编入程序本身的成本为零。</p><p>地图稳定帧的显示时间必须为正。四次冷进和四次突切记录了 16 次 GPU 完成与 16 次显示回调，其中 12 次呈现时间为零。八次都没有合格稳定图，不报告地图停绘节省。</p></section>`;
 if(g==='07')return `<section class="panel gap"><h2>31 轮静审和实机版之间差了什么</h2>${grid(['轮次','当时解决的问题'],[['R1–13','投影、页布局和首份分层集成稿'],['R14–21','双代、撤销与预算，补查中间版本'],['R22–25','冻结世界、占用图、分向建表'],['R26–31','分项限额、故障归属、原票与终库']])}
 <p>原 R31 的 84 份输入组装后可以过 Rust 检查，但全建仍带未计量位。只删除宿主拒绝判断会绕过预算复核。后来授权的 223–225 用了隔离补丁，范围收窄到单场景整幅首建，不能声称整个 R31 都在设备上验证了。</p>
 <p>两个写稿岗位各误运行一次空 Python，已随原记录保留。没有把空命令记作候选编译或测试。</p>
 <div class="gap tools">${jump('chip/solar','读表与建表代价')}${doc(P.L+'validation.md','装机限制')}</div>
 <details><summary>后段独立审查与替代思路</summary>${Object.entries(D.extra).filter(([k])=>!k.startsWith('Q')).sort().map(([k,p])=>`<p>${doc(p,k+'　'+D.titles[p].slice(0,42))}</p>`).join('')}</details></section>`;
 if(g==='Q')return `<section class="section panel"><h2>盲审怎样解读</h2><p>前四批依次核过 324、330、480、600 个编号副本，第五批为 222 的 224 张。另有 223–225 的 278 对。这些数量含重复引用。先查摘要与编号，再揭开左右方案；意见不一致的地方保留疑点。</p><p>越顶的红色光晕在两侧都高出灯头。离线模型中光晕中心高 1.07 米，可解释约 25–45 像素偏移，是否符合美术意图未定。暮光与夜间只有四张抽样，无连续时域证明。</p><div class="cols gap">${[42,43,44,45].map(i=>pic(i)).join('')}</div></section>`;
 if(g==='F1')return `<div class="panel gap"><h3>变体与支持小组</h3><p>F2 保留为替补。V 与 G 退出实飞后，V1 研究材质分派、V2 分离必需上传、V3 保留恢复凭据。G1 推迟街道读取、G2 设计光照反例、G3 缩短临时值存活期。六份支援稿都没有写回已锁定的 221 计时包。</p><p>白天和黄昏各 150 对连续画面字节相同，上传与流送也匹配。单独检查首秒时，黄昏第 0、1、2、6 帧只能匹配原版画面，找不到完全相同的上传。首秒的输入覆盖仍有缺口。</p><div class="tools gap">${doc(P.D+'jobs/F1/R2/F1/report.md','实际计时版本')}${doc(P.D+'reviews/measure/selection-221.md','支援分配')}${jump('chip','分离 FS 与 F')}${doc(P.D+'reviews/measure/entry-replay.md','入场复拍')}</div></div>`;
 return ''
}
function chip(sub){
 return heading('05　 /　 GPU','预想与实测','设备报告 Apple A20 Pro GPU，iPhone19,4，iOS 27.3。以下只解释这台设备留下的观测。芯片型号未独立核实。')+
 `<div class="tabs">${[['mat','材质成本'],['solar','查表代价'],['tiers','画质与像素'],['next','决策与投入']].map(([key,label])=>`<a class="${sub===key?'sel':''}" href="#chip/${key}">${label}</a>`).join('')}</div>
 <div class="gap" id="chiptext">${sub==='mat'?mat():sub==='solar'?sun():sub==='tiers'?tiers():next()}</div>
 ${note('<b>这台设备缺什么证据</b>　没有独立的寄存器数量、溢出、并行占用率、缓存命中率、带宽计数、分支效率、芯片实频或分项功耗。这里只把它们列作可能机制。不能把一张图变快写成硬件利用率提高，也不能用热级码推算频率。')}`
}
function mat(){return `<section class="panel"><div class="split"><div><h2>大部分信号，拆函数时就出现了</h2><p>原来的预想是先分材质，少走不相关分支。为分离贡献，保留 FS 只拆函数的对照，再让 F 增加两处提前判断。看绿穹顶 8.60–9.60 秒，主片元即负责可见像素着色的阶段。</p><p>五组交叉诊断共 40 趟，每趟预滚 60 个姿态、正式 630 个姿态。下面每格是同姿态四槽差值在 30 个姿态上的中位数。正数表示右侧用时更短。</p></div>${pic(3)}</div>
 ${flow(['A 原公式','FS 函数拆分','F 两处分类','核查最终输出'])}
 ${grid(['左 − 右 · ms','白天整帧','白天主片元','黄昏整帧','黄昏主片元'],[['A − A',0.002,-0.012,0.593,0.314],['A − FS',4.438,4.350,5.338,5.856],['A − F',5.510,5.408,5.476,5.957],['FS − F',-0.946,0.180,0.434,0.515],['A − F 换序',5.620,5.664,6.046,6.513]].map(([k,...v])=>[k,...v.map(n=>`<span class="${k==='A − A'?'':grade(n)}">${sign(n,3)}</span>`)]))}
 <p>直接比较 FS 与 F，白天整帧多花 0.946 ms，黄昏则省 0.434 ms。不能把 A−FS 和 FS−F 的中位数相加，也没有 FS 的独立实飞收益。编译器可能改变内联和临时变量存活期，缺机器码和计数器，不能把收益全归给寄存器。</p></section>
 <section class="panel gap"><h2>一个像素，能跳过哪些判断？</h2>
 <p>试着切换材质号。FS 只是把原公式移入函数，F 在两组细分条件外各加一道判断。下图按实际 221 代码简化，选用整数示例，早返回后不再执行下游判断。</p>
 <div class="tabs gap" id="swatches">${[0,35,48,51,64].map((n,i)=>`<button data-mat="${n}" aria-pressed="${i===0}">材质 ${n}</button>`).join('')}</div>
 <div id="drill" aria-live="polite"></div>
 <small>颜色标出当前经过的步骤。这里演示源码控制流，不能由框数推算 GPU 实际执行的指令数。</small></section>
 <section class="panel gap"><h2>真实航程与固定姿态要分开读</h2>
 <p>实飞时穹顶窗口每 100 ms 统计一次整帧 GPU 时间，再在同一秒内取中位数。两组白天确认都越过预设门槛。数值来自未舍入原表，末位可能和显示值相减不同。</p>
 ${grid(['确认组','整帧省时 ms','门槛 ms','超过门槛 ms'],[['balF1 · ABBA','12.193','3.432','8.762'],['balF2 · BAAB','13.799','3.524','10.275'],['balF1r · 复测','14.181','3.589','10.592']])}
 <p>两种顺序取较弱一侧，保守信号为 8.762 ms。它对应一个热点窗口，无法外推成整趟 FPS。65 个尾部间隔里没有一个落在穹顶或东岸，优化热点没有消除入场时卡顿。</p>
 <div class="gap tools">${jump('flight','回看实际帧率')}${doc(P.D+'reviews/measure/stages-221.md','固定分项')}${doc(P.R+'balanced.md','全程尾部')}</div></section>`}
function sun(){
 let day=+state.chipDay,rows=D.single.filter(r=>Number(r.period)===day),a=day?[232312,213068,371153,87833]:[334191,101134,361200,89731],n=a.reduce((s,x)=>s+x,0),groups=day?['e1','m1']:['d2','n1'];
 const read=(g,k,arm)=>avg(getRuns(g).filter(r=>r.arm===arm).map(r=>r[k]));
 return `<section class="panel"><div class="row"><h2>表能回答，飞行仍然更慢</h2>${tabs('chipDay',[[0,'白天'],[1,'黄昏']],day)}</div>
 <p class="gap">将挡光建筑投影到太阳方向的网格。粗格不能确定时查细页，遇到不确定或失效就回原来的硬件求交。只替代城市遮挡，树影、天光、间接光和车灯仍照常计算。</p>
 ${flow(['同一几何输入','粗格 → 细页',day?'先证完整近挡':'先证前方无挡','未知走硬件'])}
 <div class="cols"><div><div class="kicker">诊断库抽样 · ${day?'黄昏':'白天'}</div><b class="big">${fmt(100*(a[0]+a[1])/n,1)}% 可回答</b>
 <div style="display:flex;height:24px;overflow:hidden;border-radius:5px;margin:14px 0">${a.map((v,i)=>`<div style="width:${v/n*100}%;background:${['#09826b','#3c64a0','#c98137','#b5c3c9'][i]}"></div>`).join('')}</div>
 ${grid(['类别','抽样次数','占比'],a.map((v,i)=>[`<span style="color:${['#09826b','#3c64a0','#b76718','#76858d'][i]}">■</span> ${['确定亮','确定近暗','仍不确定','不可用'][i]}`,num(v),fmt(v*100/n,2)+'%']))}</div>
 <div><div class="kicker">普通库单帧 · 8 个城区站</div><b class="big bad">+${day?'4.066':'3.595'} ms</b><p>8 站全慢。显示的是 S 减 A 的单帧 GPU 时长中位差。诊断回答中 ${day?'52.60':'50.55'}% 访问细页。未回答的光线付出查表成本后，仍需原查询。</p><p>可能的额外工作包括查目录和页、判断有效性、同组线程走不同分支，以及临时变量跨查询存活。缺少硬件计数，无法分配各自占比，也不能说硬件光追天然总比查表快。</p></div></div>
 ${note('诊断库 P 对 '+(day?'28,517,915':'27,947,742')+' 次确定答案逐条比较，差异为 0。故意注入错误后检出 '+(day?'5,372,209':'7,224,661')+' 次，覆盖该时段全部注错误例。P 含原子计数与额外比对，14 站耗时相对 A 的倍数中位数约 '+(day?'5.91':'6.17')+'。以下分开列诊断与普通库，不能从 P 倒推 S 的实飞命中率。')}
 <details><summary>展开 ${day?'黄昏':'白天'} 14 站单帧记录</summary>${grid(['原号与场景','P 抽样回答','A ms','S ms','S − A ms','P / A'],rows.map(r=>[r.number+' '+r.scene,fmt(+r.sample_hits/r.sample_total*100,1)+'%',fmt(+r.A_elapsed_ms),fmt(+r.S_elapsed_ms),`<span class="${grade(+r.s_minus_a_ms,false)}">${sign(+r.s_minus_a_ms,3)}</span>`,fmt(+r.p_to_a,2)+'×']))}</details></section>
 <section class="panel gap"><h2>首建付出的代价</h2><p>独立首建使用同源 3,720,158 个城市三角形和原硬件光追点流，约 127.7 MiB 借入量也计费。限制为单场景、单时段、整幅建表。申请额度、临时分项峰值和进程峰值的定义各自不同。</p>
 ${grid(['225 · '+(day?'黄昏':'白天'),'A 构建 ms','S 构建 ms','其中建表 ms','A / S 进程峰 MiB'],groups.map(g=>[meta(getRuns(g)[0]),fmt(read(g,'scene','A'),1),fmt(read(g,'scene','S'),1),fmt(read(g,'construction','S'),1),['A','S'].map(k=>fmt(read(g,'peak',k)/1048576,1)).join(' / ')]))}
 <p class="small">每臂两趟均值。构建时间取启动日志中的场景 build，建表是其中一部分。这些值不加进 21 秒航程，也不能从持续 FPS 里扣掉。</p>
 ${grid(['预算口径','白天','黄昏'],[['申请额度，含借入量','425,964,100 B','577,326,260 B'],['建表临时分项峰值合计','33,818,156 B','131,878,984 B'],['主机单工人下界','409 MiB','422 MiB'],['主机普通调度下界','415 MiB','559 MiB']])}
 <p>最多 2 个工作线程，每栈请求 2 MiB。设备正常限额 768 MiB，预留 8 MiB 只约束实验，不能保证系统安全。10 MiB 对照退回原查询。早先把 414 MiB 认定为白天必退，后来发现单工人可用，故保留更正。主机边界不能当手机上限。</p>
 <details><summary>查看编译、失败注入与未装机的修复</summary><p>iOS 和 macOS Release 编译完成，9 份 Metal 源码、53 个入口。主机 94 项 07 测试和 31 项飞行测试通过，另外 3 项分别验证实际管线、流送和暂停恢复。iOS 仍有 26 项告警，Mac 有 24 项。</p><p>224 修复第二线程创建失败时可能丢失唤醒的问题，225 沿用。6 次正常启动和 18 次常规故障注入符合预期。额外主动 panic 注入使提交者和工作者共 4 次超过 6 秒，分箱 2 次异常退出。另一份异常保护补丁在主机 18 次均成功退回且释放预算，未装到手机。直接提交与恢复仍有限制。</p></details>
 <div class="gap tools">${jump('flight/solar','看四组实飞')}${jump('team/07','看十岗实现')}${doc(P.L+'validation.md','预算与故障')}${doc(P.L+'images.md','诊断原表')}</div></section>`
}
function tiers(){let rows=D.tiers.filter(x=>x[0]===(+state.chipDay?'黄昏':'白天'));
return `<section class="panel"><div class="row"><h2>更多像素，哪里更贵？</h2>${tabs('chipDay',[[0,'白天'],[1,'黄昏']],state.chipDay)}</div><div class="cols gap"><div><p>221 均衡档以 1536 × 1081 渲染，再做 MetalFX 空间超分。原生档直接渲染 2853 × 2007，内部像素约为均衡的 3.45 倍。输出尺寸相同，使用的库和重建步骤却不同。</p><p>穹顶同姿态配对，原生整帧增加 ${+state.chipDay?'46.83':'48.09'} ms，主片元增加 ${+state.chipDay?'44.18':'45.54'} ms。主片元与整帧增量接近，支持优先查材质路径。各阶段可能重叠，不能用相减后的剩余值表示其他模块的净成本。</p></div>${pic(+state.chipDay?51:3)}</div>
 ${grid(['221 固定姿态','同上传 / 总数','均衡 GPU','原生 GPU','整帧配对差','主片元配对差'],rows.map(r=>r.slice(1,7)))}
 <p class="small">单位 ms。右两列先在同姿态配对再取中位数，不一定等于前两列相减。固定姿态与实飞不是同一时间序列。</p>
 ${note('原版东岸 0.16 米宽的灯杆，在均衡内部网格只有 0.61–0.84 像素宽，三个姿态没有落在任何采样中心。原生档同段各姿态至少覆盖 36 个采样中心。两边都用 A，这项细闪与 F 的收益分开记录。原生缺箱处，前帧等待显示缓冲的中位时间是 115.714 ms，CPU 编码 1.454 ms，GPU 命令历时 220.591 ms。前后帧均有三帧在途，命令重叠。不能把这三个数字相加，也不能断言等待缓冲就是 CPU 算力不足。')}
 <div class="gap tools">${jump('flight/base','看原版实飞')}${doc(P.D+'reviews/measure/pole-221.md','灯杆覆盖')}${doc(P.D+'reviews/measure/tiers-221.md','同姿态配对')}${doc(P.R+'native.md','缺测窗口')}</div></section>`}
function next(){
 return `<section class="panel"><h2>应该更早停在哪里</h2><p>我让 07 在“能正确回答”之后继续消耗了过多时间。前九小时登记的 744 次任务运行里，359 次属于 07。已完成任务合计约 101.5 小时，其中 07 约 40.5 小时，约占 40%。这些是并行累计时长，不是实际经过时间、token 数或手机占用时间。后续装机阶段另计。</p>
 <p>普通库在 16 个城区固定站已经全部更慢。它们是风险信号，不能取代连续飞行。四种条件首轮完整对照也都更慢时，已足以停止当前方案。没有理由为负向候选继续排反序、补组或等待某个亮眼数字。</p>
 <div class="sep"></div><h2>下一轮投入 · 尚未启动</h2><div style="display:flex;border-radius:7px;overflow:hidden;margin:14px 0 22px">${[50,25,15,10].map((n,i)=>`<div style="width:${n}%;background:${['#06645c','#265472','#84552a','#41425f'][i]};text-align:center;font-size:13px;padding:10px 0;color:white">${n}%</div>`).join('')}</div>
 ${[['50%','完整材质着色器','先把同包 A、只拆函数 FS、再加提前分类的 F 分开。先确认有无同图，再让证据较强的一项与 A 比。'],['25%','GPU 并行、寄存器与分支','围绕同一个老城热点缩短临时变量生命周期，研究时段特化和同组分支。若局部变快而整帧变慢就撤。'],['15%','中间数据与带宽','同片元内只复用相同输入，后移无关读取。记录上传、额外同步和在途资源。最终反射像素不跨帧复用。'],['10%','建筑遮挡与几何','先找整批可省的几何，再检查全画对照。原序、等深胜者、投影和镜外建筑必须保留。']].map(([n,t,p])=>`<div class="role"><b class="num">${n}</b><div><h3>${t}</h3><p>${p}</p></div></div>`).join('')}
 ${note('首轮所有有效条件均慢就停止。出现画面差异、错误命中、闪烁或全程尾部明确恶化，退回 A。不降低分辨率、光追精度和画质换取成绩。')}
 <div class="gap tools">${doc(P.O+'SkyArc-225-Shader-Handout.md','最新交接单')}${doc(P.L+'STOP-07.md','停测回执')}</div></section>`
}

const kinds=[['index','时间线'],['archive','原文检索'],['cases','候选'],['rounds','迭代'],['jobs','分工'],['still','静帧'],['blind','盲审'],['impact','依赖'],['edits','编辑'],['gallery','图册']];
let corpus,loading;
async function loadDocs(){
 if(!loading)loading=(async()=>{
  if(!window.DecompressionStream)throw Error('浏览器未提供本地解压，请用新版 Safari 或 Chrome 打开，或查看 SSD 原件。');
  let bytes=Uint8Array.from(atob(D.md),v=>v.charCodeAt(0));
  let res=new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')));
  corpus=await res.json()
 })();return loading
}
function source(sub){
 return heading('06　 /　 LOGBOOK','实验档案','时间按洛杉矶当地时间。页面和内嵌报告可离线阅读。原始 PNG、逐帧 CSV 和外部附件需要原 SSD 路径。')+
 `<div class="tabs">${kinds.map(([k,l])=>`<a href="#sources/${k}" class="${k===sub?'sel':''}">${l}</a>`).join('')}</div><div class="gap" id="entries">${records(sub)}</div>`
}
function records(sub){
 if(sub==='index')return `<div class="cols"><section class="panel"><h2>从 218 到 225</h2>${historyView()}</section><section class="panel"><h2>关键原文</h2>
 <p class="small">旧稿按原时间保存。关于 07 的安排和启用状态，以停测回执与最新交接单为准。报告内命令只作史料。</p>
 ${Object.entries(D.books).map(([k,ls])=>`<div class="sep"></div><h3>${k}</h3>${ls.map(([p,t])=>`<div class="gapSm small">${doc(p,t)}</div>`).join('')}`).join('')}
 <div class="sep"></div><h3>查看数据</h3><p class="small">前段 139 趟、70,979 帧（正式 64,739），后段 33 趟、22,598 帧（正式 20,373）。合计 172 趟，含不完整组与排除项。逐趟下载保留每个截点，不能将四次截窗当四趟。</p>
 <div class="tools gap"><button class="btn" id="export">下载逐趟 CSV</button>${jump('flight/log','逐帧曲线')}${jump('sources/impact','动态依赖')}</div></section></div>`+method()
 if(sub==='gallery')return `<p class="small">报告固定编号 01–57 与原始机位编号独立。按编号查看预览、下载同号文件或打开对应原图。照片为游戏真机截取，无生成场景。</p><div class="records gap">${D.photos.map(p=>pic(p.id)).join('')}</div>`
 if(sub==='jobs'){
  let js=D.jobs,by=[...D.teams].map(x=>{let a=js.filter(j=>j.track===x.g);return [x,a,countJobs(a)]}).sort((a,b)=>b[2]-a[2]);
  return `<section class="panel"><h2>任务投向 · 前九小时</h2><p>32 个实施岗位、26 个代码审查与替代思路岗位、3 个盲审岗位。主线程负责集成和取舍。259 个登记任务产生 744 次运行，完成 730 次，14 次因 Neon 配额中止。高峰 36 个子任务加主线程。累计时长只计完成项，含并行重叠。</p>
  <canvas id="loads" class="chart gap" aria-label="前段并行任务数量随时间变化"></canvas><p class="small">各时刻活跃子任务数，来自排班事件，横轴为当地时间。后段 223–225 的专项复核与盲审另列。</p>
  ${grid(['专项','运行次数','未完成','累计小时','累计时长占比'],by.map(([x,a,h])=>[`<a href="#team/${x.g}">${x.g}　${x.name}</a>`,a.length,a.filter(z=>z.status==='failed').length,fmt(h,2),`<div class="barline" style="grid-template-columns:90px 52px"><div class="rail"><div class="fill" style="width:${100*h/countJobs(js)}%;background:var(--brand)"></div></div><span>${fmt(h/countJobs(js)*100,1)}%</span></div>`]))}
  ${grid(['实际模型','运行次数','完成','累计小时'],[...new Set(js.map(j=>j.executedModel))].map(k=>{let a=js.filter(j=>j.executedModel===k);return [mod(k),a.length,a.filter(x=>x.status==='completed').length,fmt(countJobs(a),2)]}))}
  <p>原作者接收两份独立反馈。配额用尽后由 Astra 6.3 与 Opus 5.5 Standard 一方查实现、一方提替代方案，下一轮轮换。中间轮仅追差异的部分没有算作独立复审。</p>
  <details><summary>14 次配额中断记录</summary>${grid(['专项','轮次','岗位','模型'],js.filter(j=>j.status==='failed').map(j=>[j.track,j.round,j.owner,mod(j.executedModel)]))}</details>
  <div class="gap small tools">${link(P.R+'scheduling/work.csv','744 次排班')}${link(P.R+'work-items.csv','返工与补件')}${link(P.R+'feedback.csv','393 条答复')}</div></section>
  <div class="panel gap"><h2>223–225 独立复核</h2>${Object.entries(D.extra).sort().map(([k,p])=>`<p>${doc(p,k+'　'+D.titles[p].slice(0,56))}</p>`).join('')}</div>`
 }
 const groups=D.teams.map(t=>[t.g,t.g+' '+t.name]);
 return `<section class="panel"><div class="tools">
 ${['archive','cases','rounds'].includes(sub)?`<select aria-label="按专项筛选" id="group">${opts([['all','全部专项'],...groups.filter(([k])=>sub==='archive'||k!=='Q')],state.idx)}</select>`:''}
 ${sub==='rounds'?`<select id="review" aria-label="审查状态">${opts([['all','全部状态'],['双稿回传，答复齐','已回传且答齐'],['待独审','未闭合']],state.view)}</select>`:''}
 ${sub==='still'?`<select id="stillfilter" aria-label="按版本或差异筛选">${opts([['all','全部静帧组'],['fail','有超界点'],['219','219'],['220','220'],['221','221']],state.year)}</select>`:''}
 ${sub==='blind'?`<select id="blindsel" aria-label="对照筛选">${opts([['all','278 对全部'],['same','相同'],['diff','有差异'],['regular','225 普通 A/S']],state.pairs)}</select>`:''}
 ${sub==='edits'?`<select id="editmode" aria-label="对照类型">${opts([['all','全部 264 对'],['material','同模式 A/F'],['intentional_edit','有意编辑'],['restoration','撤销、重做与拒绝']],state.mode)}</select>`:''}
 <input type="search" id="query" placeholder="${sub==='archive'?'查标题、路径或原文内容':'按编号、关键词筛选'}" aria-label="检索" value="${esc(state.search)}"></div>
 <p class="small gapSm">${({impact:'219–222 留档的 49 条影响记录。前 32 条为各时段和实现的真实冷建记录，其余列出对象与算法的影响边界。07 此处对应装机前的版本。',still:'219–221 的 90 个分组。第一列差点直接对比参考 A，超界列以本包同机位 A 多拍为准。原件可以被多个分组引用。',rounds:'124 个冻结点，101 轮双稿回传并收到 393 条原作者回复。23 个未闭合点包括 13 份终稿、07 的 R17–24、F1 与 MSL 各 R5。',archive:'内嵌 '+D.audit.length+' 份历史文档。点击即可阅读，原文包含当时的计划、缺口与判断。以最终结论为准。',cases:'前阶段冻结的 41 条记录，含 6 项转岗支援、10 组性能记录。07 在这份台账中还未装机，后段见芯片页。',blind:'保留后段原始盲号。左右按揭盲表中的模式对应原 PNG，需挂载 SSD。P 为探针，S 为普通查表。',edits:'222 的冷建实拍。主动编辑产生差异属于预期。同模式与恢复对照单独核对。A、F 是实现，edit 是场景状态。'})[sub]}</p><div id="found" class="gap"></div></section>`
}
function filtered(sub){
 let q=state.search.trim().toLocaleLowerCase(),match=x=>!q||String(x).toLocaleLowerCase().includes(q),ok=x=>state.idx==='all'||x.track===state.idx,rows=[],v='';
 if(sub==='archive'){
 rows=D.audit.filter(([p,t,h])=>(state.idx==='all'||p.includes('/'+state.idx+'/')||(state.idx==='07'&&p.startsWith(P.H)))&&(match(p+t+h)||match(corpus?.[p]||'')));
 v=rows.slice(0,100).map(([p,t,h])=>`<div style="border-top:1px solid var(--line);padding:11px 0;overflow-wrap:anywhere">${doc(p,t.slice(0,96)||p.split('/').pop())}<div class="small mono">${esc(p.split('/').slice(-5).join('/'))}　·　${h.slice(0,12)}</div></div>`).join('');
 if(rows.length>100)v+=`<p class="small">先列前 100 项。缩小检索范围或点击下方查看全部。</p><button class="btn" id="more">展开余下 ${rows.length-100} 份</button>`;
 }else if(sub==='rounds'){rows=D.iterations.filter(r=>ok(r)&&(state.view==='all'||state.view===r.review_state)&&match(Object.values(r).join(' ')));v=rounds(rows)}
 else if(sub==='cases'){
 rows=D.cand.filter(r=>ok(r)&&match(Object.values(r).join(' ')));
 v=rows.map(r=>`<details><summary>${esc(r.id)} · ${esc(r.owner)}　${esc(r.hypothesis)}</summary>
 <p>${esc(r.observed_scope)}　·　${esc(r.observation)}</p>${[['判断修正',r.misjudgment],['处理',r.revision],['止步原因',r.stop_reason],['替代思路',r.alternative]].map(([k,t])=>`<p><b>${k}　</b>${esc(t)}</p>`).join('')}
 <div class="tools small gap">${r.evidence.split('|').filter(Boolean).map(p=>doc(p,p.split('/').slice(-2).join('/'))).join('')}<a href="#team/${r.track}">该组详情 →</a></div></details>`).join('')
 }else if(sub==='still'){
 rows=D.still.filter(r=>(state.year==='all'||state.year===r.build||(state.year==='fail'&&+r.beyond_pixels))&&match([meta({p:r.period,q:r.q}),r.arm,r.build,r.table,r.at].join(' ')));
 v=grid(['版本','对照表','路径','时段与档位','图片','参考最少拍数','差点','超界图','超界点','超界峰差','峰值原号与坐标'],rows.map(r=>[r.build,r.table,r.arm,meta({p:r.period,q:r.q}),r.images,r.a_samples_min,num(r.raw_changed),r.beyond_images,`<span class="${+r.beyond_pixels?'bad':''}">${num(r.beyond_pixels)}</span>`,r.max_excess,r.at||'—']))+`<div class="gap tools">${link(P.R+'quality/still_comparisons.csv','1,722 条比对')}${link(P.R+'quality/originals.csv','2,402 个原图路径')}${doc(P.R+'quality.md','前段画面调查')}</div>`
 }else if(sub==='impact'){
 const names={base:'基准',remove:'拆除',move:'移动',rebuild:'重建',paint:'换色',undo:'撤销',redo:'重做',reject:'拒绝'};
 rows=D.impact.filter(r=>match([names[r.action],r.batch?(+r.period?'黄昏':'白天'):'',...Object.values(r)].join(' ')));
 v=rows.map(r=>`<details><summary>${r.batch?(+r.period?'黄昏':'白天')+' · '+r.arm+' · ':''}${esc(names[r.action]||r.action)}　<small>${esc(r.object_id)}　${esc(r.owner)}</small></summary>
 <p>${esc(r.old)}　→　${esc(r.new)}</p>
 ${[['区域','swept_and_receivers'],['主图与背景','primary_and_background'],['投影','shadow'],['反射与水体','mirror_water_glass'],['加速结构与编号','AS_and_hit_id'],['材质与纹理','material_texture'],['间接光与灯光','indirect_and_lights'],['可复用范围','permitted_reuse'],['实际观测','observed'],['限制','not_verified_or_stop']].map(([n,k])=>`<p><b>${n}　</b>${esc(r[k])}</p>`).join('')}
 <div class="gap small tools">${r.photos.split('|').filter(Boolean).map((p,i)=>link(p,'原机位 '+pad(i+1))).join('')}${r.evidence?doc(r.evidence,'依据'):''}</div></details>`).join('')
 }else if(sub==='blind'){
 rows=D.blind.filter(r=>(state.pairs==='all'||(state.pairs==='same'&&r.pixels==='0')||(state.pairs==='diff'&&+r.pixels>0)||(state.pairs==='regular'&&(+r.number<=96||(+r.number>=103&&+r.number<=128))))&&match([r.number,r.scene,r.group,r.role,r.build,r.left_mode,r.right_mode].join(' ')));
 v=grid(['原号','包','机位','时段 / 档','左原图','右原图','差点','峰差'],rows.map(r=>[r.number,r.build,esc(r.scene),meta({p:r.period,q:r.quality}),link(P.H+r.left_file,r.left_mode),link(P.H+r.right_file,r.right_mode),num(r.pixels),r.peak]))
 }else if(sub==='edits'){
 let tr={old_front:'原址正面',old_back:'原址背面',move_front:'近址正面',move_back:'近址背面',rebuild_front:'远址正面',rebuild_back:'远址背面',base:'基准',reject:'拒绝',remove:'删除',move:'移动',paint:'换色',rebuild:'异地重建',undo:'撤销',redo:'重做'};
 rows=D.edits.filter(r=>(state.mode==='all'||state.mode===r.purpose)&&match([r.id,tr[r.view],r.edit,tr[r.edit],r.view,+r.period?'黄昏':'白天'].join(' ')));
 v=grid(['原号','机位','时段','原图 1','原图 2','差点','峰差'],rows.map(r=>[r.id,tr[r.view],+r.period?'黄昏':'白天',link(r.a_path,r.source_arm+' '+tr[r.source_edit]),link(r.b_path,r.arm+' '+tr[r.edit]),num(r.changed),r.peak]))
 }
 $('found').innerHTML=`<div class="kicker" aria-live="polite">${rows.length} 项 ${sub==='archive'&&!corpus?' · 当前检索标题与路径':''}</div>`+v;
 if($('more'))$('more').onclick=()=>{$('more').outerHTML=rows.slice(100).map(([p,t])=>`<p class="gapSm">${doc(p,t||p)}</p>`).join('')}
}
function loadChart(){
 let c=$('loads'),w=c.clientWidth,h=228;c.width=w*2;c.height=h*2;let ctx=c.getContext('2d');ctx.scale(2,2);
 const X=t=>30+(w-44)*(t-7200)/(9*3600),Y=n=>200-4.75*n;
 ctx.font='12px system-ui';ctx.fillStyle='#506870';for(let k=0;k<=36;k+=9){ctx.fillText(k,5,Y(k)+4);ctx.fillRect(29,Y(k),w-42,.25)}
 for(let k=2;k<=11;k+=w<540?2:1)ctx.fillText(k+'h',X(k*3600)-9,221);
 let prev=0;ctx.beginPath();ctx.moveTo(30,200);
 for(let [t,n] of D.concur){let [h,m,s]=t.split(':').map(Number),x=X(h*3600+m*60+s);ctx.lineTo(x,Y(prev));ctx.lineTo(x,Y(n));prev=n}
 ctx.lineTo(w-15,200);ctx.strokeStyle='#08695f';ctx.stroke();ctx.lineTo(30,200);ctx.fillStyle='#087a651f';ctx.fill();ctx.fillStyle='#08695f';ctx.fillText('峰值 36 个并行子任务',36,16)
}
function exportCSV(){
 let cols=['build','block','p','q','stage','slot','letter','arm','heat','power','issue','run'],text=[cols.concat(['cut_ms',...D.metrics,'oldtown_fps','dome_fps','east_fps','source_sha']).join(',')];
 for(let r of D.runs)for(let c of [0,500,1000,2000])text.push(cols.map(k=>r[k]).concat([c,...r.w[c],r.seg[1],r.seg[2],r.seg[4],r.source]).map(a=>'"'+String(a??'').replaceAll('"','""')+'"').join(','));
 let url=URL.createObjectURL(new Blob(['\ufeff'+text.join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='skyarc-flights.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000)
}
let current,sub,last;
function init(){
 if($('swatches')){
 const examples={0:['跳过原值组','跳过取整组','街道铺装'],35:['跳过原值组','进入取整组','原值 35 分支'],48:['进入并继续','进入取整组','街道铺装'],51:['进入原值组','无须再判','原值 51 返回'],64:['跳过原值组','进入取整组','取整 64 分支']};
 let bs=[...$('swatches').querySelectorAll('button')];
 for(const b of bs)b.onclick=()=>{let n=+b.dataset.mat;bs.forEach(x=>x.setAttribute('aria-pressed',x===b));$('drill').innerHTML=flow([`输入 · ${n}`,...examples[n].map((x,i)=>`<span class="${/跳过|无须/.test(x)?'small':'good'}">${['47–53','取整 ≥ 32','输出路径'][i]}<br>${x}</span>`)])};bs[0].click()
 }
 if($('dept'))$('dept').onchange=e=>{location.hash='team/'+e.target.value};
 if($('scrub'))initImage(sub);
 if($('trace'))initTrace();
 if($('loads'))loadChart();
 if($('export'))$('export').onclick=exportCSV;
 for(let id of ['cohort','pick'])if($(id))$(id).onchange=e=>{if(id==='pick'){location.hash='flight/log/'+e.target.value}else{state.cohort=e.target.value;refresh()}};
 if($('query')){
  for(let [id,key] of [['group','idx'],['review','view'],['blindsel','pairs'],['stillfilter','year'],['editmode','mode']])if($(id))$(id).onchange=e=>{state[key]=e.target.value;filtered(sub)};
  $('query').oninput=e=>{state.search=e.target.value;filtered(sub)};filtered(sub);
  if(sub==='archive'&&!corpus)loadDocs().then(()=>{if($('query')&&sub==='archive')filtered(sub)}).catch(()=>{});
 }
}
function refresh(){
 if(current==='flight'){$('flightBody').innerHTML=flightBody(sub);document.querySelectorAll('[data-key=cut]').forEach(a=>a.setAttribute('aria-pressed',a.dataset.value===state.cut))}
 if(current==='chip')$('chiptext').innerHTML=sub==='solar'?sun():tiers();
 init()
}
function render(){
 let [p,id,z]=location.hash.slice(1).split('/');
 current=Object.keys(nav).includes(p)?p:'home';
 sub=id||({flight:'f',team:'F1',chip:'mat',image:'15',sources:'index'})[current];
 if(current==='flight'&&sub==='log'){state.pick=blocks.includes(z)?z:'balF1';state.launch='0'}
 if(current==='flight'&&sub!==last)state.cohort='0';
 if(current==='sources'){state.idx='all';state.year='all';state.view='all';state.mode='all';state.pairs='all';state.search=''}
 last=sub;
 $('nav').innerHTML=Object.entries(nav).map(([k,v])=>`<a href="#${k}" ${k===current?'aria-current="page"':''}>${v}</a>`).join('');
 app.innerHTML=({home,team:teamView,flight,chip,image:imagePage,sources:source})[current](sub);
 document.title=nav[current]+' · SkyArc 飞行复盘';
 window.scrollTo(0,0);init()
}
async function openDoc(p){
 $('readtitle').textContent='记录原文';$('doc').innerHTML=`<div class="small" style="overflow-wrap:anywhere">${link(p,'SSD 原件')}　${esc(p)}</div><pre id="raw">正在读取内嵌记录…</pre>`;
 $('reader').showModal();$('reader').scrollTop=0;
 let el=$('raw');try{await loadDocs();el.textContent=corpus[p]}catch(err){el.textContent=String(err)}
}
document.addEventListener('click',e=>{
 let el=e.target.closest('button');if(!el)return;
 let {key,value,photo:n,read}=el.dataset;
 if(key){state[key]=value;refresh()}
 if(n){let x=photo(+n);$('readtitle').textContent='图 '+pad(n)+'　'+x.cap;$('doc').innerHTML=`<img src="${x.src}" alt="${x.cap}"><div class="gap tools"><a download="${x.file}" href="${x.src}">下载 ${x.file}</a>${link(x.path,'原始 PNG')}</div><p style="overflow-wrap:anywhere" class="small">原图 SHA-256　${x.sha}</p>`;$('reader').showModal();$('reader').scrollTop=0}
 if(read)openDoc(read)
});
$('close').onclick=()=>$('reader').close();$('top').onclick=()=>window.scrollTo(0,0);
$('search').onclick=()=>{location.hash='sources/archive';setTimeout(()=>$('query')?.focus(),50)};
window.addEventListener('hashchange',()=>{if($('reader').open)$('reader').close();render()});
window.addEventListener('resize',()=>{if($('trace'))$('frame').oninput();if($('loads'))loadChart()});
render();

