function facets(){
 let when=0,part='main_f';
 function past(){
  const ordered=['A-A','A-FS','FS-F'].map(label=>e.stages221.find(v=>v[0]===label&&v[1]===when&&v[2]===part));
  const fmt=x=>(x>0?'+':'−')+F(Math.abs(x),3);
  const c=ordered[2],mixed=c[5]*c[6]<0;
  $('priorVal').innerHTML=table(['对照','中位差 ms','正向姿态','相邻 1','相邻 2'],ordered.map(r=>[r[0].replace('-',' − '),fmt(r[3]),r[4]+' / 66',fmt(r[5]),fmt(r[6])]))+
   '<p>从 A 到 FS，有 '+ordered[1][4]+' 个姿态耗时下降。'+(mixed?'再从 FS 到 F，两组相邻配对的变化方向相反，增益不稳定。':'再从 FS 到 F，两组都略有改善。考虑同码 A 的波动，仍不能据此认定有净收益。')+'</p>';
 }
 pick('priorTime',[[0,'白天'],[1,'晴昏']],0,k=>{when=+k;past()});
 pick('priorMetric',[['main_f','主片元'],['gpu','整帧 GPU']],'main_f',k=>{part=k;past()});
 const colors=['t','blue','warm','violet','sub'];
 const mats=e.materials, pages=e.pages;
 $('mats').innerHTML=table(['分组','对象数','带直接玻璃的对象','三角形','直接玻璃三角形','材质 31'],mats.map(v=>[v.title,v.n==null?'—':int(v.n),v.glass==null?'—':int(v.glass),int(v.tri),int(v.gtri),v.mat31]));
 pick('pagenav',pages.map(t=>[t.page,t.page]),'13',k=>{
  let r=pages.find(r=>r.page===+k);
  $('pagebar').innerHTML=mats.map((t,i)=>'<i style="width:'+(100*r[t.key]/r.triangles)+'%;background:var(--'+colors[i]+')" title="'+t.title+' '+int(r[t.key])+'"></i>').join('');
  $('pagekeys').innerHTML=mats.map((t,i)=>'<span><i style="background:var(--'+colors[i]+')"></i>'+t.title+' '+int(r[t.key])+'</span>').join('');
  let note=+k===5?'全页普通，但加入后静态选择多切两次，超过两次上限。':+k>=13&&+k<=17?'属于 13–17 页连续普通组。五页合计仍有 65,088 个直接玻璃三角形。':+k===19?'96 个三角形含材质 31，不能无条件移除此分支。':'保留通用 F，避免按多数对象给整页贴错标签。';
  $('pagelabel').innerHTML='<b>第 '+k+' 页　·　'+int(r.triangles)+' 个三角形</b><br>'+note;
 });
 let grain='L0',zone='old';
 function coverage(){
  const rr=e.hints.filter(r=>r.level===grain&&r.window===zone).sort((a,b)=>a.arm.localeCompare(b.arm));
  let [a,b]=rr;
  $('hintdata').innerHTML=wrap(row('按外形',a.hint_pct,100,'%','t')+row('按能力',b.hint_pct,100,'%','blue'))+'<p>'+int(a.frames)+' 帧，原有 '+int(a.parents)+' 次立面绘制。</p>'+table(['分法','可选绘制','新增绘制','标签切换'],rr.map(v=>[v.arm,int(v.hint_draws),int(v.extra_draws),int(v.hint_changes)]))+
   '<p class="hint">'+({'L0':'整页统一选择，保持绘制不拆分。','L1-0':'按原有绘制范围选择，不拆分绘制。','L1-10':'可在原地块边界分段。每帧最多新增原绘制数的十分之一，向下取整。'})[grain]+' 切换次数按帧累加，首次绑定另计。</p>';
 }
 pick('grain',[['L0','整页'],['L1-0','按绘制'],['L1-10','可多 10% 绘制']],'L0',k=>{grain=k;coverage()});
 options('hintwin',[['old','老城'],['east','东岸'],['route','正式全程'],['low','低密区'],['away','城外'],['all_flight','含预滚']],'old',k=>{zone=k;coverage()});
 $('busytable').innerHTML=table(['旧 F','窗口命令数','命令中位 ms','重叠相邻对','扣除入口重叠 ms','去重后每帧 ms'],e.busy.map(t=>[t.run.slice(0,2),t.n,F(t.median,3),t.overlap,F(t.entry_overlap_ms,3),F(t.busy,3)]));
}
facets();
