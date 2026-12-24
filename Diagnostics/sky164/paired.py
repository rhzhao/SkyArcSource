from pathlib import Path
import csv,json,hashlib,shutil
src=Path('reports/apple163')
d=Path('reports/apple164')
root=Path('/tmp/sky164')
views=json.JSONDecoder().raw_decode((src/'views.js').read_text().split('=',1)[1])[0]
profiles=[('rt','163','硬件光追'),('mobile','mobile','移动光追预算'),('raster','raster','关闭光追'),('eco','eco','省电')]
rows=list(csv.DictReader((d/'quality.csv').open()))
lut={(x['id'],x['profile']):x for x in rows}
pairs=[];count=0
for record in views:
 n=record['n']
 if not (d/'frames'/(n+'.png')).exists():continue
 v={k:record[k] for k in ['n','name','time','pos']}
 v['src']={};v['metrics']={}
 for k,old,label in profiles:
  if (n,k) not in lut:continue
  new=Path('frames') if k=='rt' else Path('frames')/k
  (d/new).mkdir(parents=True,exist_ok=True)
  cand=d/new/(n+'.png')
  if k!='rt':shutil.copyfile(root/('deliver-'+k)/cand.name,cand)
  before=Path('../apple163/frames')/old/cand.name
  v['src'][k]=[str(before),str(new/cand.name)]
  q=lut[n,k]
  v['metrics'][k]=[int(q['changed_pixels']),int(q['max_channel_delta'])]
  count+=1
  for path,prefix in zip(v['src'][k],['before','after']):
   fp=d/path
   assert fp.stem==n and fp.is_file()
   expect=next(r[prefix+'_sha256'] for r in csv.DictReader((d/'checks'/('deliver-'+k+'-compare.csv')).open()) if r['id']==n)
   assert hashlib.sha256(fp.read_bytes()).hexdigest()==expect
 pairs.append(v)
assert count==114 and len(pairs)==44
doc=(src/'compare.html').read_text()
doc=doc[:doc.index('<header>')]+'''<header><b>SKYARC　/　A1</b><small>0.10.12　·　Mac Metal　·　1024 × 640</small></header>
<div class="row"><div><h1 id="heading"></h1><div id="coords"></div></div>
<div><button id="prev" aria-label="上一机位">←</button> <select id="shot" aria-label="机位"></select> <button id="next" aria-label="下一机位">→</button></div></div>
<div class="switch" id="switch"><span>左　Build 163　 /　 右　Build 164</span><select id="profile" aria-label="两侧画质配置"></select><button id="reset">居中</button></div>
<figure id="stage"><img id="after" alt=""><img id="before" alt=""><div id="split"></div><input id="slider" aria-label="左图显示比例" type="range" min="0" max="100" value="50" step="0.1"><div id="notice" role="status"></div></figure>
<div class="raw" id="raw"></div><p id="comment"></p>
<footer><nav id="bookmarks" aria-label="重点机位"></nav><span>拖动分界线　·　← → 切换机位</span></footer>
<p><small>按原编号保留 01–40、45–48。41–44 是旧版界面，跳过。移动光追预算在 Mac 上模拟，所有对照都在界面与超分之前取样。<a href="quality.csv">逐图差值</a>　<a href="bench.html">性能对照</a></small></p>
</main>
<script>
'use strict';
const views=VIEW_DATA,labels=LABEL_DATA;
const $=id=>document.getElementById(id);
let index=0, token=0, choice='rt';
views.forEach((v,i)=>$('shot').add(new Option(v.n+'　'+v.time+' · '+v.name,String(i))));
for(const n of ['01','03','15','19','20','33','34','45','47','48']){
 const a=document.createElement('a'); a.href='#'+n; a.textContent=n; $('bookmarks').append(a);
}
function adjust(){$('stage').style.setProperty('--cut',$('slider').value+'%')}
function jump(i){if(views[i])location.hash=views[i].n}
function paint(){
 const v=views[index], k=$('profile').value, stamp=++token;
 $('stage').classList.add('loading'); $('raw').replaceChildren(); $('notice').textContent='载入中…';
 let loaded=0;
 v.src[k].forEach((path,i)=>{
  const img=$(i?'after':'before'),text=v.n+' · Build '+(163+i)+' · '+labels[k],link=document.createElement('a');
  link.href=path;link.target='_blank';link.rel='noopener';link.textContent=text+' 原图 ↗';$('raw').append(link);
  img.onload=()=>{if(stamp===token&&++loaded===2){$('stage').classList.remove('loading');$('notice').textContent=''}};
  img.onerror=()=>{if(stamp===token)$('notice').textContent='无法读取 '+path};
  img.alt=text+' · '+v.time+' · '+v.name;img.src=path;
 });
 const [n,peak]=v.metrics[k];
 $('comment').textContent=n?'与 163 归档相比，有 '+n+' 个像素不同。最大单通道差 '+peak+' / 255。这些颜色在 163 同位置重拍中均出现过。':'两侧 655,360 个像素完全一致。';
}
function show(){
 index=Math.max(0,views.findIndex(v=>v.n===location.hash.slice(1)));const v=views[index];
 $('heading').textContent=v.n+'　'+v.name+' · '+v.time;
 $('coords').textContent=v.pos.length?'XYZ　'+v.pos.slice(0,3).join(' / ')+' m　　方位 '+v.pos[3]+'°　俯仰 '+v.pos[4]+'°':'飞行首帧　·　同一初始状态';
 $('prev').disabled=index===0;$('next').disabled=index===views.length-1;$('shot').value=index;
 const el=$('profile'); el.replaceChildren(); for(const k of Object.keys(v.src)) el.add(new Option(labels[k],k));
 el.value=v.src[choice]?choice:'rt';
 for(const a of $('bookmarks').children)a.setAttribute('aria-current',String(a.textContent===v.n));
 paint();
}
$('slider').oninput=adjust;$('reset').onclick=()=>{$('slider').value=50;adjust()};$('prev').onclick=()=>jump(index-1);$('next').onclick=()=>jump(index+1);
$('shot').onchange=()=>jump(+$('shot').value);
$('profile').onchange=()=>{choice=$('profile').value;paint()};
window.addEventListener('hashchange',show);
window.addEventListener('keydown',e=>{if(e.altKey||e.ctrlKey||e.metaKey||e.target.matches('select,input'))return;
 if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();jump(index+(e.key==='ArrowLeft'?-1:1))}});
show();
</script></html>
'''
doc=doc.replace('VIEW_DATA',json.dumps(pairs,ensure_ascii=False)).replace('LABEL_DATA',json.dumps({k:v for k,_,v in profiles},ensure_ascii=False))
(d/'compare.html').write_text(doc)
print(len(pairs),count,'pairs checked')
