from pathlib import Path
p=Path('gallery.py')
s=p.read_text()
key="if (parent/'matched-pixels.csv').exists():"
new="""a['timeline']={}
for r in rows('timeline'):
 if r['run'] not in ('run1','hot'):continue
 u=a['timeline'].setdefault(key(r),{}).setdefault(r['id'],dict(rep=int(r['representative']),span=float(r['span_ms']),med=float(r['median_span_ms']),bars=[]))
 u['bars'].append([r['key'],r['stage'],*[float(r[f]) for f in ['v_start','v_ms','f_start','f_ms']]])
if '--final' in sys.argv:assert len(a['timeline'])==6 and all(len(x)==56 for x in a['timeline'].values())
"""
assert s.count(key)==1
p.write_text(s.replace(key,new+key))
p=Path('gallery.html')
s=p.read_text();m='<details><summary>逐航段结果与最慢一秒'
s=s.replace(m,'''<h2 id="timeTitle"></h2><p class="hint sub">取时间跨度最接近本机位 8 次中位数的那次实测。上下两行依次是顶点与片元，横向重叠表示两类计数覆盖同一段时间。点一段颜色可以查看原始通道、起止时间和样本号。</p>
<div class="c" id="timemode"></div><div class="c" id="legend"></div><div id="clock"></div>
<div id="clockStatus" role="status"></div>
<p class="hint sub">横轴零点是该次测得的首个顶点时间戳，取已采样通道的末端为止。部分区间会有未标记的工作或空隙，包括超分。不能据此直接推算整帧上屏时间或 GPU 利用率。159 的凝结云在主场景中绘制。188 和 192 的树影在定帧预热后命中缓存，飞行中会重新绘制。</p>
'''+m)
key='</style>'
css="""#timemode,#legend{margin:12px 0}#legend{gap:5px 17px}#legend span{white-space:nowrap;color:var(--mut);font-size:13px}#legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
#clock .row{display:grid;grid-template-columns:98px 1fr;align-items:center;border-bottom:1px solid var(--line);line-height:1.5;padding:7px 0}#clock strong,#clock small{display:block}
#clock .track{background:repeating-linear-gradient(to right,#93afc333 0,#93afc333 1px,transparent 1px,transparent 20%);border-right:1px solid #93afc333}
#clock .axis{display:flex;justify-content:space-between;color:var(--mut);font:12px ui-monospace,Menlo,monospace;margin-left:98px}#clock .lane{position:relative;height:24px;margin:3px 0;background:#9bbfd909}#clock .lane button{position:absolute;top:0;border-radius:1px;min-height:0;height:24px;min-width:0;border:0;padding:0;color:#07141c;font-size:12px;font-weight:600;overflow:hidden;text-align:center;white-space:nowrap;outline-offset:1px}
#clock .lane button:hover,#clock .lane button:focus{outline:2px solid #fff;z-index:2}#clockStatus{color:var(--ac);min-height:50px;padding:10px 0;font-size:14px}
@media(max-width:600px){#clock .row{grid-template-columns:78px 1fr}#clock .axis{margin-left:78px;font-size:11px}#clock strong,#clock small{font-size:12px}#timemode button{font-size:13px}}
"""
s=s.replace(key,css+key)
s=s.replace('setZone(state.zone);pair();perf(state.subset);passData();','setZone(state.zone);pair();perf(state.subset);passData();timing();')
key="function passData(){"
insert="""const channels={cloud:['体积云','#afc3d8'],sun:['机身日影','#f7c26b'],mirror:['平面倒影','#7bace8'],main:['主场景','#64d4bd'],vapour:['凝结云','#f39192'],aa:['抗锯齿','#b498e9'],composite:['合成','#e2e99d']};
state.mode=0;
function timing(){
 const id=pad(state.n),h=$('clockStatus');$('timeTitle').textContent=id+'　GPU 时间线';
 fill('timemode',['均衡','原生','两档同轴'].map((t,i)=>tab(t,()=>{state.mode=i;timing()},i===state.mode)));
 $('legend').innerHTML=Object.values(channels).map(v=>'<span><i style="background:'+v[1]+'"></i>'+v[0]+'</span>').join('');
 let list=variants.map((v,i)=>({key:v,t:data.timeline[v]?.[id],i})).filter(a=>a.t&&(state.mode===2||(state.mode===1?a.i<3:a.i>=3)));
 let scale=Math.max(5,...list.map(s=>Math.ceil(s.t.span/5)*5));
 $('clock').innerHTML='<div class="axis">'+Array.from({length:6},(_,n)=>'<span>'+(n*scale/5)+(n===5?' ms':'')+'</span>').join('')+'</div>';
 h.textContent='';
 let start;
 list.forEach(({t,i})=>{
  const row=document.createElement('div');row.className='row';
  row.innerHTML='<div><strong>'+labels[i]+'</strong><small>'+num(t.span,2)+' ms</small></div>';
  const track=document.createElement('div');track.className='track';row.append(track);
  for(let j=0;j<2;j++){
   const lane=document.createElement('div');lane.className='lane';track.append(lane);
   for(let [k,caption,vs,vl,fs,fl] of t.bars){
    const t0=j?fs:vs,dt=j?fl:vl,lab=channels[k];
    const text=id+'　'+labels[i]+'　第 '+t.rep+' 次　·　'+lab[0]+' / '+(j?'片元':'顶点')+'　'+num(t0,3)+' – '+num(t0+dt,3)+' ms，共 '+num(dt,3)+' ms　·　'+caption;
    const b=document.createElement('button');b.title=text;b.setAttribute('aria-label',text);
    b.style.left=t0*100/scale+'%';b.style.width='max(1px, '+(dt*100/scale)+'%)';b.style.background=lab[1];
    if(dt/scale>(innerWidth<640?.24:.13))b.textContent=num(dt);
    b.onclick=b.onfocus=b.onmouseenter=()=>{h.textContent=text};lane.append(b);
    if(!start&&k==='main'&&j===1)start=b
   }
  }
  $('clock').append(row)
 });if(start)start.onclick();
}
"""
s=s.replace(key,insert+key)
p.write_text(s)
