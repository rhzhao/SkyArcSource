from pathlib import Path
w=Path(__file__).resolve().parent
p=w/'index.in.html'
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
edit('第 11 次','第 11 次')if False else None
edit('原始 PNG','全尺寸 PNG')
edit('<div class="card" id="gallery"><div class="rowhead"><h3>定点 001–030</h3>','<div class="card" id="gallery"><div class="rowhead"><h3 id="viewName">定点 001–030</h3>')
edit('<div class="chips" id="choices"></div>',"""<div id="sets" class="toggle" aria-label="选择图组"></div><div class="chips" id="choices"></div>
<p class="hint" id="previewMeta"></p>""")
edit('<div class="card"><div class="rowhead"><h3>连续画面 031–270','<div class="card"><div class="rowhead"><h3>连续画面 031–270')
edit('<div class="duo"><div class="card"><h3>为什么停掉只改管线的方案','@@EXTRA@@\\n<div class="duo"><div class="card"><h3>为什么停掉只改管线的方案'.replace('\\n','\n'))
edit('<div id="ablation"></div>','<div id="ablation"></div>')if False else None
edit('<div class="duo"><div class="card"><div class="rowhead"><h3>老城每 100 毫秒',"""<div class="card"><h3>为什么 GPU 花 54 毫秒，画面每秒还能有 33 帧</h3>
<p class="cpu-explain">相邻两帧可以同时在 GPU 上执行。两次旧 F 经过老城，各有 75 帧，74 对相邻命令都重叠。把它们占用的时间合并，每帧约 29.6 毫秒，与 33.7 FPS 对应的显示间隔接近。</p>
<div id="busytable"></div>
<p class="hint">先扣掉跨入老城窗口的上一条命令已覆盖的时间，再按本窗命令数平均。命令耗时中位数包含重叠。两种定义都不等于某个着色器的独占成本。<a href="evidence/busy.csv">修订后的复算表</a></p>
</div>
<div class="duo"><div class="card"><div class="rowhead"><h3>老城每 100 毫秒""")
edit('细格对应像素','细格对应像素')
edit('仅示意屏幕分组，没有读到 GPU 辅助线程的实际调度。</small>','仅示意屏幕分组，没有读到 GPU 辅助线程的实际调度。</small><div class="links"><button data-showpair="275">查看 275 · 玻璃记录对应的主色</button></div>')
edit('<div id="blindTable"', '<div class="links"><a href="evidence/display-files.csv">逐图编号与摘要</a><a href="evidence/signed.csv">盲审逐点数据</a></div><div id="blindTable"')
edit("if(k==='blind')loadPair(currentPair,false);","if(k==='blind')loadPair(currentPair,false);")
edit('const surf=e.surface;', '@@EXTRAJS@@\nconst surf=e.surface;')
edit("let a=pic[i];currentPair=i;sel.value=''+i;","""let a=pic[i],gid=groupIndex(i);currentPair=i;sel.value=''+i;
 if(gid!==grid)makeGrid(gid);
 let added=i>=270;
 $('viewName').textContent=groupNames[gid];
 $('previewMeta').textContent=added?'补充定位图，未纳入盲审。L 为第 '+(Number(a.reps[0])+1)+' 遍，R 为第 '+(Number(a.reps[1])+1)+' 遍。'+(i===274?'第五轮 W′，同次玻璃反射记录。':'第六轮旧 F，右侧为同帧四遍的多数参照，保留全部样本。'):'盲审时的原编号与左右顺序。'+(a.duplicate?'这对内容与前面的图对重复，按内容去重只计一次。':'')+(i<30?'原件为 PNG。':'原件为 BGRA，这里是逐像素核对过的无损 PNG。');
 $('prev').setAttribute('aria-label','上一对图片');$('next').setAttribute('aria-label','下一对图片');""")
edit("a.id+' · '+a.source+' · '+a.serial+' 帧", "a.id+' · '+seriesName(a)+' · '+a.serial+' 帧")
edit("side===a.test?'试验侧':'参照侧'", "added?'第 '+(Number(a.reps[side==='L'?0:1])+1)+' 遍':side===a.test?'试验侧':'参照侧'")
edit("sel.innerHTML=pic.map((p,i)=>'<option value=\"'+i+'\">'+p.id+'　'+p.source+'</option>').join('');", """let grid=-1;
const groupNames=['定点 001–030','HLP · 031–090','F · 091–150','F · 151–210','HLP · 211–270','定位 271–275'];
const stops=[0,30,90,150,210,270,275],groupIndex=i=>stops.findIndex(x=>x>i)-1;
function seriesName(a){return a.layer==='main'||a.layer==='post'?(a.source==='obs4-W'?'W′':'旧 F')+' '+(a.layer==='main'?'主色':'后处理'):a.source}
sel.innerHTML=pic.map((p,i)=>'<option value="'+i+'">'+p.id+'　'+seriesName(p)+'</option>').join('');
$('sets').innerHTML=groupNames.map((title,i)=>button(title,i,'set')).join('');
$('sets').onclick=ev=>{let b=ev.target.closest('[data-set]');if(b)loadPair(stops[+b.dataset.set])};
function makeGrid(g){
 grid=g;
 $('sets').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.set===g)));""")
edit("$('choices').innerHTML=pic.map((p,i)=>button(","$('choices').innerHTML=pic.slice(stops[g],stops[g+1]).map((p,i)=>button(")
edit("+'<small>'+p.source+' · '+p.serial+'</small>',i,'key')).join('');","+'<small>'+seriesName(p)+' · '+p.serial+'</small>',i+stops[g],'key')).join('');\n}")
edit('=>[id,s,num,t,n,p,r?',"""=>['<button type="button" data-showpair="'+id+'">'+id+'</button>',s,num,t,n,p,r?""")
edit("activate(false);\n</script>","""document.addEventListener('click',ev=>{
 let b=ev.target.closest('[data-showpair]');if(!b)return;
 let id=Number(b.dataset.showpair)-1;if(id<0||id>=pic.length)return;
 const reveal=()=>{loadPair(id);$('gallery').scrollIntoView({block:'start'});sel.focus({preventScroll:true})};
 if(location.hash==='#blind')reveal();
 else {currentPair=id;window.addEventListener('hashchange',reveal,{once:true});location.hash='blind'}
});
activate(false);
</script>""")
p.write_text(s)
s=(w/'build.py').read_text().replace(" change(\"const surf=e.surface;\",", """ change('@@EXTRA@@',source('extras.in.html'))
 change('@@EXTRAJS@@',source('extras.js'))
 change("const surf=e.surface;",""")
(w/'build.py').write_text(s)

