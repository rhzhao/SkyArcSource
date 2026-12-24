'use strict';
const $=id=>document.getElementById(id);
const db=JSON.parse($('source').textContent), imgs=new Map(db.photos.map(i=>[+i.id,i]));
const names={nora:'绿穹顶',park:'公园俯视',near:'广场近景',handover:'道路中景'}, labels={day:'白天',dusk:'黄昏'};
const views=Object.keys(names),fmt=n=>Number(n).toFixed(2),number=n=>n.toLocaleString('zh-CN');
const facts={
nora:['绿穹顶右侧的湖岸','看游乐设施后面的草地。白天树下有朝左的短影，黄昏能看到白馆前的树列投出斜影。远景无法逐棵辨认。'],
park:['球道、草地和白色广场','白天看灰顶小屋左下方的橙树和白色广场，黄昏看左下树林。树影越过道路伸向场馆，两版的建筑投影和水面细节有差别。'],
near:['看细树干和冠影边缘','这里最容易看出两版区别。白天 A1 的冠影比 Dev 更方，树根附近略亮。A1 的旧图也有这个现象。'],
handover:['树影跨过弯道','这一带处于远近阴影交接区。白天广场上有短影，黄昏能沿着同一条长影从草地追到道路和广场。']};
let view='park',period='day',clockPeriod='day',pair=[],currentMark=null,seq=0;
function pressed(id,v){$(id).querySelectorAll('[data-v]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.v===String(v))))}
function hook(id,fn){$(id).querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>fn(b.dataset.v))}
function split(v){
 const a=Math.max(0,Math.min(100,Number(v)));
 $('wipe').value=String(a);$('viewer').style.setProperty('--cut',a+'%');$('handle').hidden=a===0||a===100;
 $('wipe').setAttribute('aria-valuetext','左图 '+a.toFixed(0)+'%，右图 '+(100-a).toFixed(0)+'%');
 pressed('show',a);
}
function restore(){
 $('viewer').style.setProperty('--z',1);$('viewer').style.setProperty('--tx','0%');$('viewer').style.setProperty('--ty','0%');
 $('pin').hidden=true;currentMark=null;$('spotnote').textContent='选取标记可查看 4 倍局部和 A1 亮度读数。';pressed('spots','');
}
function mark(i,idx){
 if(currentMark===idx){restore();split(50);return}
 const z=4,x=i.x/1536,y=i.y/1081,tx=Math.min(0,Math.max(1-z,.5-z*x)),ty=Math.min(0,Math.max(1-z,.5-z*y));
 Object.entries({'--z':z,'--tx':tx*100+'%','--ty':ty*100+'%','--focusX':(tx+z*x)*100+'%','--focusY':(ty+z*y)*100+'%'}).forEach(([k,v])=>$('viewer').style.setProperty(k,v));
 $('pin').hidden=false;currentMark=idx;split(38);pressed('spots',idx);
 $('spotnote').textContent='A1 该处 3×3 平均亮度（0–255）｜手机 '+i.phone_luma.toFixed(1)+'，Mac 修复后 '+i.mac_new_luma.toFixed(1)+'，修复前 '+i.mac_old_luma.toFixed(1)+'。';
}
function ref(p){return 'photos/'+p.name}
function pick(){
 const mode=$('mode').value,rev=['revisit','devvisit'].includes(mode),daylight=mode==='daylight',old=['newold','devold'].includes(mode);
 if(rev)view='park';
 const n=1+4*views.indexOf(view)+(period==='dusk'?2:0);
 const base=n+20+(mode==='devold'||mode==='devvisit'?0:1);
 let ids,tags;
 if(daylight){const b=2+4*views.indexOf(view);ids=[b,b+2];tags=['A1 · 白天','A1 · 黄昏']}
 else if(rev){ids=[base,base+36];tags=['首次到达','离开后回访']}
 else if(old){ids=[base,base+20];tags=['修复后','修复前']}
 else{const i=n+(mode==='mac'?20:0);ids=[i,i+1];tags=['Dev','A1']}
 pair=ids.map(id=>imgs.get(id));
 if(!pair.every(x=>x&&x.view===view)||ids[0]>=ids[1])throw Error('编号错误');
 $('views').hidden=rev;$('period').hidden=daylight;
 pressed('views',view);pressed('period',period);
 $('meta').textContent=(rev?'公园俯视 · ':'')+'相机 Y '+Number(pair[0].eye_y).toFixed(1)+' m';
 const ticket=++seq;
 $('warning').hidden=true;
 pair.forEach((p,j)=>{
   const a=$(j?'b':'a'),img=$(j?'right':'left');
   a.href=ref(p);a.innerHTML='<b>'+p.id+'</b> · '+tags[j];img.alt=p.id+' '+p.device+' '+p.variant+' '+labels[p.period]+' '+names[p.view]+' '+tags[j];
   img.onerror=()=>{if(seq===ticket)$('warning').hidden=false};img.src=ref(p);
 });
 $('scene').textContent=(pair[0].device==='Duo'?'IPHONE DUO':'MAC')+' / '+(daylight?'白天与黄昏':labels[period]);
 $('title').textContent=facts[view][0];
 $('observation').textContent=facts[view][1];
 let m;
 if(rev){
   $('observation').textContent='镜头离开公园约 11 公里后，切回固定机位。两次稳定画面的文件完全相同。回程没有单独的位姿记录，不能据此确认中途物体是否卸载。';
   $('diff').textContent='PNG 文件 SHA-256 相同，RGBA 差异为零。';
 }else if(daylight){
   $('diff').textContent='两边都是手机上的 A1。太阳高度不同，适合看阴影的方向和长度。';
 }else{
   m=old?db.changes.find(r=>r.b===ids[0]):db.paired.find(r=>+r.dev===ids[0]);
   if(old&&view==='near')$('observation').textContent=mode==='newold'?'A1 保留原有近景深度阴影。该机位在白天和黄昏的修复前后均完全相同，细树干影偏淡的问题仍在。':'Dev 改用完整的城市树木索引，消除了近处每格树木数量限制。树干和树冠的形状、亮度在此处有变化。';
   if(old&&view!=='near')$('observation').textContent=(period==='day'?'注意树冠左下的短影。':'低角度阳光把树影拉长。')+({park:'对照双馆旁的广场和球道。旧版能看见树冠，却缺了大片落影。',nora:'绿穹顶右侧的湖岸绿地与白馆前的树列是重点，放大可见。',handover:'沿着道路看影子有没有断开。旧版在交接区的树影明显偏弱。'})[view];
   $('diff').textContent=m.changed?'整图 '+number(m.changed)+' 像素有变化（'+fmt(m.pct)+'%），RGB 平均绝对差 '+fmt(m.meanAbs)+' / 255。':'整张原图逐像素一致。';
 }
 const markers=db.spots.filter(s=>Number(s.phone)===n+1);
 $('spotbox').hidden=daylight||rev||mode==='devold';$('spots').replaceChildren();
 markers.forEach((m,i)=>{const b=document.createElement('button');b.textContent=m.label+' ↗';b.dataset.v=i;b.onclick=()=>mark(m,i);$('spots').appendChild(b)});
 restore();split(50);
}
$('mode').onchange=pick;
hook('views',v=>{view=v;pick()});
hook('period',p=>{period=p;clockPeriod=p;pick();trace()});
hook('show',v=>split(v));$('wipe').oninput=e=>split(e.target.value);
$('reset').onclick=()=>{restore();split(50)};
const timing=(period)=>db.timing.filter(r=>r.platform==='Duo'&&r.period===period);
function cards(){
 $('cards').innerHTML=Object.keys(labels).map(p=>{
   const pair=timing(p);const d=pair[0].gpu_p50-pair[1].gpu_p50;
   return '<div class="panel stat"><div class="row"><h3>'+labels[p]+'</h3><div class="saving">中位耗时少 '+d.toFixed(2)+' ms · '+(d/pair[0].gpu_p50*100).toFixed(1)+'%</div></div><div class="statrow header"><span></span><span>0–50 ms</span><span>中位数</span><span>P95</span></div>'+pair.map(r=>'<div class="statrow '+r.variant.toLowerCase()+'"><b>'+r.variant+'</b><div class="track"><div style="width:'+2*r.gpu_p50+'%"></div></div><b>'+fmt(r.gpu_p50)+'</b><span>'+fmt(r.gpu_p95)+'</span></div>').join('')+'</div>'
 }).join('');
}
function trace(){
 pressed('chartperiod',clockPeriod);
 const t=timing(clockPeriod),series=t.map(r=>db.frames[r.tag]),f=+$('scrub').value;
 const w=Math.max(218,Math.round($('curve').getBoundingClientRect().width)),x=k=>38+(w-59)*k/60,y=m=>10+167*(50-m)/22;
 const text=(x,y,s,anch='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anch+'" style="font:11px var(--mono);fill:var(--weak)">'+s+'</text>';
 let path='';
 for(let m=30;m<=50;m+=5)path+='<path d="M38 '+y(m)+' H'+(w-21)+'" stroke="var(--line)"/>'+text(30,y(m)+4,m,'end');
 for(let i=0;i<=60;i+=w<395?30:15)path+=text(x(i),200,(7.8+i/30).toFixed(1)+'s');
 for(let j=0;j<2;j++)path+='<polyline points="'+series[j].map((d,i)=>x(i)+','+y(+d.gpu_ms)).join(' ')+'" fill="none" stroke="var(--'+(j?'a1':'dev')+')" stroke-linejoin="round" stroke-width="2.1"/>';
 path+='<path d="M'+x(f)+' 9 V180" stroke="var(--weak)" stroke-dasharray="3 3"/>';
 series.forEach((s,j)=>{path+='<circle cx="'+x(f)+'" cy="'+y(+s[f].gpu_ms)+'" r="4" fill="var(--'+(j?'a1':'dev')+')" stroke="var(--card)" stroke-width="1.5"/>'});
 $('curve').setAttribute('viewBox','0 0 '+w+' 210');$('curve').innerHTML=path;
 $('frameStats').textContent=labels[clockPeriod]+' · '+fmt(series[0][f].time_s)+' s　Dev '+fmt(series[0][f].gpu_ms)+' ms　A1 '+fmt(series[1][f].gpu_ms)+' ms';
 $('raw').innerHTML=t.map(r=>'<a href="records/'+r.tag+'-flight.csv">'+r.variant+' '+labels[clockPeriod]+'原始帧表 ↗</a>').join('');
}
$('curve').onpointermove=e=>{if(e.pointerType==='touch'&&!e.buttons)return;const b=$('curve').getBoundingClientRect();$('scrub').value=Math.round(60*(e.clientX-b.left-38)/(b.width-59));trace()};
$('scrub').oninput=trace;
hook('chartperiod',p=>{clockPeriod=p;trace()});
for(const p of db.photos){
 const a=document.createElement('a');a.target='_blank';a.rel='noopener';a.href=ref(p);
 a.innerHTML='<b>'+p.id+'</b>'+p.device+' '+p.variant+' '+labels[p.period]+' '+names[p.view]+' · '+(p.state==='return'?'回访':p.state==='after'?'改后':'改前');$('gallery').appendChild(a)
}
function readState(){
 const args=new URLSearchParams(location.search);
 const m=args.get('mode'), v=args.get('view'),p=args.get('period');
 if([...$('mode').options].some(opt=>opt.value===m))$('mode').value=m;
 if(views.includes(v))view=v;
 if(Object.keys(labels).includes(p))period=clockPeriod=p;
}
readState();pick();cards();trace();window.addEventListener('resize',trace);
