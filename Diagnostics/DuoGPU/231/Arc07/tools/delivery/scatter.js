function initDifferences(){
 const svg=$('oldDots'),bar=$('oldIndex'),band=$('whichBand');
 const keys=[['1','sub','1'],['2–4','t','2-4'],['5–15','blue','5-15'],['16–63','violet','16-63'],['≥64','warm','64+']];
 const color=x=>x>=64?4:x>=16?3:x>=5?2:x>=2?1:0;
 let station='575',mode='main',set=[],meta;
 const rgb=v=>'<i class="rgbcue" style="background:rgb('+v.join(',')+')"></i><code>'+v.join(' · ')+'</code>';
 const fmt=v=>v>0?'+'+v:String(v);
 const select=()=>{
  const it=+bar.value,p=set[it];if(!p)return;
  $('comparePair').dataset.px=String(p[0]);$('comparePair').dataset.py=String(p[1]);
  $('oldState').textContent=(it+1)+' / '+int(set.length);
  $('pin').setAttribute('transform','translate('+(p[0]+.5)+','+(p[1]+.5)+')');
  $('diffValues').innerHTML='<b>坐标 ('+p[0]+', '+p[1]+')　·　该连通区 '+p[3]+' 点</b><p>第 '+(meta.rep+1)+' 次　'+rgb(p[4])+'<br>第 '+(meta.reference+1)+' 次　'+rgb(p[5])+'</p>ΔRGB　<code>'+p[4].map((q,i)=>fmt(q-p[5][i])).join('　')+'</code>';
 };
 const show=()=>{
  let code=station+mode,a=e.dist[code];meta=a.meta;
  set=a.pts.filter(p=>band.value==='all'||color(p[2])===+band.value);
  if(!set.length)return;
  bar.max=set.length-1;bar.value=0;bar.disabled=set.length===1;
  $('oldLegend').innerHTML=keys.map(([title,c,key])=>'<span><i style="background:var(--'+c+')"></i>'+title+' 级　'+(meta.bands[key]||0)+'</span>').join('');
  let paper='';
  for(let x=384;x<1536;x+=384)paper+='<path d="M'+x+' 0v1081" stroke="var(--line)" stroke-width="3"/>';
  for(let y=270;y<1081;y+=270)paper+='<path d="M0 '+y+'h1536" stroke="var(--line)" stroke-width="3"/>';
  paper+=set.slice().reverse().map(p=>'<circle cx="'+(p[0]+.5)+'" cy="'+(p[1]+.5)+'" r="'+(5+color(p[2])*.9)+'" fill="var(--'+keys[color(p[2])][1]+')"><title>'+p[0]+', '+p[1]+'　'+p[2]+' 级</title></circle>').join('');
  svg.innerHTML=paper+'<g id="pin" stroke="var(--ink)" stroke-width="4.5" fill="none" pointer-events="none"><circle r="27"/><path d="M-48 0h15m66 0h15M0 -48v15m0 66v15"/></g>';
  let hdr=station==='575'?'首遍与后三遍不同':'第二遍与其余三遍不同';
  $('diffStats').innerHTML='<h3>'+hdr+'</h3><p>第 '+(meta.rep+1)+' 次减第 '+(meta.reference+1)+' 次，'+int(meta.points)+' 个变化点。最大通道差 '+meta.peak+' 级。按含对角的八邻域分成 '+meta.components+' 块，最大 '+meta.largest+' 点。</p>';
  let target=(station==='575'?271:273)+(mode==='post'?1:0);
  $('comparePair').dataset.showpair=String(target);
  $('comparePair').textContent='查看 '+target+' · '+(mode==='post'?'后处理':'主色')+'画面';
  let tt=e.reps.filter(v=>v.serial===+station);
  $('pairTable').innerHTML=table(['批次','遍次','F 参照遍次','主色差点','峰值','后处理差点','峰值','上传次数','上传字节','树影刷新'],tt.map(r=>[r.run,r.rep+1,r.ref_rep+1,r.main,r.main_peak,int(r.post),r.post_peak,r.uploads,int(r.charged),r.leaf?'是':'否']));
  let s=station==='575'?'首遍有四次上传和一次树影刷新。上一轮同机位也有相同记录，四次颜色却都一致。仅靠上传和刷新无法解释差异。':'这一个主色变化在右边缘。它与前一次离线重画实验的差点不在同一位置。';
  $('diffNotes').innerHTML='<p>'+s+'</p><p class="hint">第六轮 Mac 旧 F 未写出表面编号。差异不能借用其他批次的材质或命中解释。颜色按原始 8 位值显示，透明度都没变。</p>';
  select();
 };
 const reset=()=>{
  let hist=e.dist[station+mode].meta.bands;
  band.innerHTML='<option value="all">全部</option>'+keys.map(([title,c,key],i)=>'<option value="'+i+'" '+(hist[key]?'':'disabled')+'>'+title+' 级 · '+(hist[key]||0)+' 点</option>').join('');
  band.value='all';show();
 };
 bar.oninput=select;band.onchange=show;
 $('location-panel').addEventListener('focusdot',ev=>{
  const [x,y]=ev.detail;
  const index=()=>set.findIndex(p=>p[0]===x&&p[1]===y);
  if(index()<0){band.value='all';show()}
  if(index()>=0){bar.value=index();select()}
 });
 svg.onclick=ev=>{
  let xy=svg.createSVGPoint();xy.x=ev.clientX;xy.y=ev.clientY;let offset=xy.matrixTransform(svg.getScreenCTM().inverse());
  let best=Infinity,at=0;set.forEach(([x,y],i)=>{const score=(x+.5-offset.x)**2+(y+.5-offset.y)**2;if(score<best){best=score;at=i}});bar.value=at;select()
 };
 pick('whichStation',[['575','第 575 帧'],['322','第 322 帧']],'575',k=>{station=k;reset()});
 pick('whichLayer',[['main','主色'],['post','后处理']],'main',k=>{mode=k;reset()});
 $('n9').innerHTML=table(['批次','帧','像素坐标','变化遍次','材质','变动方向','Δ RGB'],e.detail.map(([run,s,x,y,odd,tag,axis,col])=>[run,s,'('+x+', '+y+')',odd,tag===null?'无戳':tag,axis===null?'未知':axis==='x'?'横向':'纵向',col.slice(0,3).map(fmt).join('　')]));
}
initDifferences();
