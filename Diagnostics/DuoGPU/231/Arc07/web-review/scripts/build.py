from pathlib import Path
from html import escape
import csv, json, re, os
Q=Path(__file__).resolve().parents[1];D=Q.parent;T=Q/'stage';E=T/'evidence';A=Q/'qa';S=Q/'scripts'
read=lambda name:(S/name).read_text()
load=lambda name:json.loads((A/(name+'.json')).read_text())
def replace(src,old,new):
 assert src.count(old)==1,(old[:70],src.count(old));return src.replace(old,new)
def between(src,first,past,value):
 start=src.index(first);end=src.index(past,start);return src[:start]+value+src[end:]
def j(d):return json.dumps(d,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e')
g=load('enriched');clips=load('compact');imgs=load('small');big=load('table')
assert len(g)==403
# Reused screenshots inherit the same preview size on both sides of every comparison.
large={g[n-1]['uid'+s] for n in (3,17,27,271,279,293,296,301,312,313,315,318,333,343,388) for s in 'LR'}
while True:
 joined={a['uid'+s] for a in g if a['uidL'] in large or a['uidR'] in large for s in 'LR'}
 if joined==large:break
 large=joined
for k in large:imgs[k]=big[k]
assert all((a['uidL']in large)==(a['uidR']in large) for a in g)
cases=[
('P1 · 管线专用化','Mac　/　微小可复现','窄路由 P1A 五张相同。扩大到 21 页的 P1B，三张共 8 点，峰值仅 2 级。后续四轮在相同位置复现。停止晋级的依据是严格同图要求。',[1,4,11,22,323,324,325,326,327]),
('TILE / D3 · 切段','Mac　/　更改绘制边界','按地块切段，五张共 2,112 点变化。只给第 7 页加一个断点，同机位就有 614 点变化。换缓冲及偏移得到相同图样，未切段复画为零差。',[3,17,19,26,318,319,320,321,322]),
('旧 F · 重复绘制','Mac　/　参照本身有波动','连续回放 120 对中仅两对不同。另一次在 575 机位连续复画，左翼下亮檐由亮变暗。主色变 333 点，后处理变 1,216 点。后者不能全部归为额外错误。368 是另一个机位的旧 F 对照。',[5,6,20,28,95,129,271,272,273,274,349,359,363,364,368]),
('FB / FT / FH · 材质分支','iPhone　/　228、229','FB 将材质分支合并，五图共差 2,140 点。FT 删除推断不可达的分支，差 2,067 点；FH 再按编号分流，结果与 FT 完全相同。主要是窗带局部变化。它们在白天被叫停，未拍这些候选的黄昏图。',[8,12,13,23,27,276,277,278,279,280,281,282,283,284,285]),
('HLP · 辅助线程','Mac　/　暂缓','五个定点及 120 对连续画面与所选 F 一致。玻璃入口的空改副本却有 1 个蓝通道差 1 的点。先解决对照稳定性，没有证据把这处变化算到 HLP。',[10,31,91,151,211,328,329]),
('W / C / N · 记录开关','Mac　/　同版重复','W 记录玻璃方向，C 只记表面编号，N 记录法线，撇号表示另一批。388 只有 3 个差点，其中左垂尾外有 1 个亮点相差 118 级。缺少对应立面记录，暂不能归因。',[275,365,376,380,384,388,389,390,394,398,403]),
('FR / FW / FC · 同图也会停','iPhone　/　228、230','拆出反射的 FR 在老城多用约 0.86 ms。线程分流 FW 有八个窗口变慢。高度采样 FC 两次方向相反。图中取同机位的绿穹顶，性能结论来自独立实飞。',[286,287,288,289,290]),
('V · 建筑裁剪','iPhone　/　221','28 个机位中有 7 个超出原版五拍的变化范围，共 2,677 点。七组都在这里。293 与 296 的同一窗格在日、昏分别出现 68 和 74 级变化，周围楼体轮廓仍可对齐。',[291,292,293,294,295,296,297]),
('GS · 玻璃拆分','iPhone　/　221','五拍 A 形成每个像素、每个通道的取值范围。超出范围的共 7 张、2,871 点。302 和 307 虽然与首拍不同，却各自与另一拍 A 一致。白天图样与 FT 重合，成因未定。',[298,299,300,301,302,303,304,305,306,307,308,309]),
('S / P / I · 诊断干扰','iPhone　/　223、225','225 不带探针的 S 在 28 个机位同图，实飞因慢而搁置。相同镜头的 P 加入探针，313 一张就变了 54 万多点。不能拿诊断库的变化评价正式画质。316 与 317 是计数开关对照。',[310,311,312,313,314,315,316,317]),
('X2 / X3 · 延迟求值','Mac　/　小样与全帧分开','330 的 24 B 小样变 136 点，每点仅差 1 级。60 B 和队列小样同图，队列未见节省。X2 全帧首次在 550 机位变了 7 个主色像素，三次复查没重现。另有 314、534 的差异，参照 F 自己也会变化。',[330,331,332,333,334,335,336,337,338,339,340,341,342,343,344,345,346,347,348])]
def cardcase(t,o,d,ns):
 assert ns==sorted(set(ns))
 return '<div class="example"><div><h4>'+t+'</h4><small>'+o+'</small></div><p>'+d.replace('；','。')+'</p><div class="toggle">'+''.join('<button data-showpair="%03d" title="%s">%03d</button>'%(n,escape(g[n-1]['source']),n) for n in ns)+'</div></div>'
cover=[(3,'L','地块切段','变了 1,123 点，峰值 64'),(27,'L','229 FT · 东岸窗带','变了 1,488 点，峰值 19'),(271,'L','旧 F · 同一机位','复画差 333 点，峰值 132'),(293,'R','221 V · 建筑裁剪','变了 470 点，峰值 68')]
def coverShot(n,s,name,count):
 a=g[n-1];src=big[a['uid'+s]]
 return '<button class="cover" data-showpair="%03d"><span class="num">%03d-%s <span>%s ↗</span></span><img alt="%03d-%s %s" src="%s"><div class="caption"><strong>%s</strong><small>%s</small></div></button>'%(n,n,s,a['platform'],n,s,name,src,name,count)
home=read('home.html').replace('@@COVERS@@',''.join(coverShot(*it)for it in cover))
routes=[a for a in g if a['kind']=='路线' and a['count']]
uniqueRoutes={};[uniqueRoutes.setdefault(a['first'],a)for a in routes]
bright=[a for a in uniqueRoutes.values() if a['at32']]
assert len(routes)==46 and len(uniqueRoutes)==29 and sum(q['peak']<=3 for q in uniqueRoutes.values())==6
assert [(a['id'],a['at32']) for a in bright]==[('003',1),('017',4),('293',4),('296',5),('318',1)]
assert g[26]['single']==752 and g[26]['at8']==23 and g[26]['at32']==0
assert g[270]['at64']==41 and g[292]['at64']==g[295]['at64']==1
gallery=read('gallery.html').replace('@@CASES@@',''.join(cardcase(*it)for it in cases))
gallery=replace(gallery,'<article class="card" id="casebook">',read('near.html')+'<article class="card" id="casebook">')
gallery=replace(gallery,'<button data-photo-section="casebook">方案索引</button>', '<button data-photo-section="near">看原色局部</button><button data-photo-section="casebook">方案索引</button>')
gallery=replace(gallery,'<div class="toggle spaced" id="quickFilters">','''<div id="strengthBars" aria-label="按峰值分级，点选筛选"></div><p class="hint">条长为该档占全部 403 组的比例。分档方便找图，不代表视觉严重性评分。下方筛选只作用于缩略图，主图的前后箭头按全局编号移动。</p><div class="toggle spaced" id="quickFilters">''')
home=replace(home,'<button data-open-index="phone">','<button data-photo-section="near">12 组原色局部</button><button data-open-index="phone">')
for a in g:
 assert a['uidL']in imgs and a['uidR']in imgs
 for i in set([a["peakIndex"],a["denseIndex"]]) if a["count"] else []:
  x,y=a['points'][i][:2]
  key=str(max(0,min(a['width']-65,x-32)))+'_'+str(max(0,min(a['height']-51,y-25)))
  for s in 'LR':assert key in clips[a['uid'+s]]
src=(Q/'prior/index.html').read_text()
five=''.join('<button data-showpair="{0}"><b>{0}　{1}</b><span>共 {2:,} 点</span><strong>{3} 点 ≥ 32 级</strong></button>'.format(a['id'],who,a['count'],a['at32']) for a,who in zip(bright,['切段','切段','白天 V','黄昏 V','断点']))
gallery=replace(gallery,'<div id="five" class="spotlight"></div>','<div id="five" class="spotlight">'+five+'</div>')
pat='<script id="data" type="application/json">'
x0=src.index(pat)+len(pat);x1=src.index('</script>',x0)
data=json.loads(src[x0:x1]);src=src[:x0]+'INJECT_DATA_HERE'+src[x1:]
for row in g:
 for key in ('rawL','rawR','ref'):
  if row.get(key):row[key]=os.path.relpath(row[key],D)
data.update(gallery=g,photos=imgs,clips=clips,x1=load('x1'))
data['extra']['links'][0:0]=[
 ['新增图证',[['12 组原色对比','closeups.html'],['全部 806 张','photos.html'],['图证说明和核验','evidence/photo-verification.md'],['浏览器逐号核验','evidence/photo-browser.csv']]],
 ['图证明细',[[title,'evidence/'+filename+'.csv']for title,filename in [('403 组图对','photo-index'),('原图来源和摘要','all-photos'),('逐组计数','photo-differences'),('坐标与差值','photo-points'),('三份观察','review-403'),('X1 分支','x1-branch-locations')]]],
 ['追加复核',[[k+' 原件',(Q/'review'/k/'report.md').as_uri()]for k in ('G1','G2','G3','06')]]
]
src=replace(src,'</style></head>',read('styles.css')+'</style></head>')
src=replace(src,'<div id="headline" class="kpis"></div></article>','<div id="headline" class="kpis"></div></article>\n'+home)
src=between(src,'<section id="blind" hidden>','<section id="teams" hidden>',gallery)
src=replace(src,"imgDir='file:///Volumes/SkyArcStorage/Deliveries/DuoGPU231/originals/'","imgDir='originals/'")
src=replace(src,"blind:'盲审'","blind:'图证'")
src=replace(src,"function activate(scroll=true){","function activate(scroll=true,explicit){")
src=replace(src,"if(location.hash==='#'+b.dataset.go)activate();else location.hash=b.dataset.go","goSection(b.dataset.go)")
src=replace(src,"window.addEventListener('hashchange',()=>activate());","""function goSection(k){if(location.hash!=='#'+k)try{history.pushState(null,'','#'+k)}catch{}activate(true,k)}
window.addEventListener('hashchange',()=>activate());""")
src=replace(src,"window.addEventListener('hashchange',go,{once:true});location.hash='detail'","goSection('detail');go()")
src=replace(src,"let k=location.hash.slice(1);if(!Object.hasOwn(nav,k))k='overview';",r"""let k=explicit||location.hash.slice(1),section=['near','casebook','photoBrowser','x1map','decisionsIndex'].includes(k)?k:null,target=/^pair-(\d{3})$/.exec(k);
 if(section||target&&Number(target[1])>=1&&Number(target[1])<=pic.length)k='blind';
 if(!Object.hasOwn(nav,k))k='overview';""")
src=replace(src,"if(k==='blind')loadPair(currentPair,false);","if(k==='blind'){let id=target?Number(target[1])-1:currentPair;loadPair(id,id!==currentPair||!$('iL').hasAttribute('src'));if(section){if(section==='x1map')$(section).open=true;$(section).scrollIntoView({block:'start'});return}}")
src=between(src,'let currentPair=0;',"$('returnPoint').onclick=",read('gallery.js')+read('near.js'))
after=src.index("$('returnPoint').onclick=")
src=src[:after]+between(src[after:],'sel.onchange=()=>loadPair(Number(sel.value));','function motion(){','')
src=between(src,"document.addEventListener('click',ev=>{\n let b=ev.target.closest('[data-showpair]');","activate(false);","")
src=replace(src,'<div id="disposition"></div>', '''<div class="links"><button data-photo-section="casebook">逐项核对淘汰方案的画面 →</button><button data-photo-section="x1map">X1 材质分支位置图</button><button data-open-index="candidate">全部候选变图</button></div><div id="disposition"></div>''')
src=replace(src,'<div class="rowhead spaced"><h3>旧 F 两趟</h3>', '''<div class="links"><button data-open-index="phone">往期真机截图 · 47 组</button><button data-showpair="027">229 FT · 东岸窗带</button><button data-showpair="293">221 V · 楼窗亮点</button></div><p class="hint">231 这轮消融记录可比较时间，没有相应的成对手机截图。图证页按实际包号标明图源。</p><div class="rowhead spaced"><h3>旧 F 两趟</h3>''')
src=replace(src,'<div id="fc" class="spaced"></div>','<div id="fc" class="spaced"></div><div class="links"><button data-showpair="001">001 · 原盲审</button><button data-showpair="323">323 · 常量 true</button><button data-showpair="326">326 · 字面 true</button><button data-showpair="328">328 · 空改</button></div>')
src=replace(src,'<div id="micro" class="spaced"></div>','<div id="micro" class="spaced"></div><div class="links"><button data-showpair="003">003 · 地块切段</button><button data-showpair="318">318 · 单断点</button><button data-showpair="322">322 · 不切段</button></div>')
src=replace(src,'<noscript>请在本地浏览器允许 JavaScript，或查看同目录的 report.md 和 evidence 文件夹。</noscript>','<noscript>可直接查看 <a href="photos.html">全图目录</a>，或在本地浏览器打开此报告使用滑动对照。</noscript>')
src=replace(src,'<a href="evidence/photo-index.csv">403 组目录</a>','<a href="closeups.html">原色局部独立页</a><a href="photos.html">静态全图目录</a><a href="evidence/photo-index.csv">403 组目录</a>')
src=src.replace('#number{max-width:180px}#sets{margin-bottom:14px}#pairTitle{font-size:15px}', '').replace('#number{max-width:128px}', '')
src=replace(src,"INJECT_DATA_HERE",j(data))
(T/'index.html').write_text(src)
print('Report',len(src.encode()), 'unique payloads',len(imgs),'clips',sum(map(len,clips.values())))
simple=(Q/'prior/summary.html').read_text()
simple=replace(simple,'<script>','<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">'+''.join('<a style="flex:1;min-width:130px;font-size:12px;color:inherit" href="index.html#pair-%03d">%03d-%s · %s ↗<img style="width:100%%;border-radius:6px;display:block;margin-top:4px" alt="%03d-%s" src="%s"></a>'%(n,n,s,z,n,s,imgs[g[n-1]['uid'+s]])for n,s,z,_ in cover[:3])+'</div><p><a style="color:inherit" href="index.html#blind">打开图证 · 403 组</a>　<a href="closeups.html">原色局部</a>　<a href="photos.html">静态全图目录</a></p><script>')
(T/'summary.html').write_text(simple)

static=['''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Arc07 · 403 组原图目录</title>
<style>
:root{color-scheme:light dark;--ink:#112d38;--sub:#536873;--line:#d3dfdf;--surface:#f3f6f5;--t:#007367}@media(prefers-color-scheme:dark){:root{--ink:#e2ecec;--sub:#afc1cc;--line:#36535c;--surface:#122f3a;--t:#70dbc9}}
*{box-sizing:border-box}body{font:15px/1.6 system-ui,sans-serif;color:var(--ink);margin:0 auto;max-width:1050px;padding:16px}
nav{display:flex;flex-wrap:wrap;gap:8px}nav a{padding:4px 10px;background:var(--surface);border-radius:6px}a{color:var(--t);text-decoration:none}a:hover{text-decoration:underline}
article{border-top:1px solid var(--line);padding:18px 0 26px}article:target{border-top:3px solid var(--t)}
div{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
small{display:block;color:var(--sub)}img{display:block;width:100%;height:auto;margin-top:6px;border-radius:8px}h1,h2{margin:4px 0 12px}h2{font-size:18px}p{margin:9px 0}footer{text-align:right}
@media(max-width:500px){div{gap:6px}body{padding:11px;font-size:13px}h2{font-size:16px}}
</style></head><body><header id="all"><a href="index.html#blind">← 返回对照工具</a>　<a href="closeups.html">12 组原色局部</a><h1>Arc07　原图目录</h1><p>403 组，按编号先左后右。缩略图仅供定位，选择图片打开 PNG 原件。每组保留不同像素的总数和 0–255 的通道峰值。手机截图均来自往期实测，231 的本轮手机试飞没有配对截图。</p><nav>''']
jumps=[(1,30,'定点'),(31,90,'HLP'),(91,150,'F'),(151,210,'F'),(211,270,'HLP'),(271,275,'定位'),(276,290,'材质'),(291,309,'裁剪与玻璃'),(310,317,'探针'),(318,329,'切段'),(330,348,'延迟着色'),(349,364,'旧 F'),(365,385,'玻璃'),(386,403,'法线')]
static.extend('<a href="#p%03d">%03d–%03d %s</a>'%(l,l,h,label)for l,h,label in jumps)
static.append('</nav><p><a href="evidence/photo-index.csv">目录 CSV</a>　<a href="evidence/all-photos.csv">806 张来源</a></p></header>')
for a in g:
 id=a['id']
 static.append('<article id="p%s"><small>%s · %s · %s · %s</small><h2>%s　%s　%s</h2><div>'%(id,a['platform'],a['period'],a['caption'],a['serial'],id,escape(a['source']),escape(a['place'])))
 for side,tag in [('L','left'),('R','right')]:
  fn=id+'-'+side+'.png'
  static.append('<a href="originals/%s" target="_blank" rel="noopener">%s-%s　%s ↗<img loading="lazy" decoding="async" alt="%s" width="%d" height="%d" src="%s"></a>'%(fn,id,side,escape(a[tag]),fn,a['width'],a['height'],imgs[a['uid'+side]]))
 static.append('</div><p><b>%s　·　峰值 %d</b>　%s</p><footer><a href="index.html#pair-%s">查看 %s 局部 ↗</a>　<a href="#all">返回目录 ↑</a></footer></article>'%(format(a['count'],',')+' 个像素变化'if a['count']else '像素相同',a['peak'],escape(a['note']),id,id))
(T/'photos.html').write_text(''.join(static)+'</body></html>')

from ast import literal_eval
offers=literal_eval(read('near.js').split('const closeExamples=')[1].split('];')[0]+']')
assert [x[0] for x in offers]==[11,17,27,271,279,293,296,313,318,333,343,388]
examples=[]
for (k,title,note),short in zip(offers,['常量','切段','FT','旧 F','FB','日窗','昏窗','探针','断点','首轮','同轨','法线']):
 a=g[k-1];n=a['count'];bins=[a['single'],n-a['at8']-a['single'],a['at8']-a['at32'],a['at32']]
 assert n>0 and min(bins)>=0 and sum(bins)==n
 it=dict(id=a['id'],short=short,title=title,note=note,peak=a['peak'],n=n,time=a['period'],source=('Mac 离屏' if a['platform']=='Mac' else '往期 iPhone'),w=a['width'],h=a['height'],bins=bins,region=[])
 for s,label in [('L','left'),('R','right')]:
  it[s]=dict(thumb=big[a['uid'+s]], label=a[label])
 for name in ('peakIndex','denseIndex'):
  i=a[name];x,y,*v=a['points'][i];ox=max(0,min(x-32,a['width']-65));oy=max(0,min(y-25,a['height']-51));key=f'{ox}_{oy}'
  it['region'].append(dict(x=x,y=y,px=x-ox,py=y-oy,delta=max(map(abs,v)),rgb=a['rgb'][i],L=clips[a['uidL']][key],R=clips[a['uidR']][key]))
 examples.append(it)
(T/'closeups.html').write_text(replace(read('closeups.html'),'@@JSON@@',j(examples)))
print('Closeups',len(examples),(T/'closeups.html').stat().st_size)
