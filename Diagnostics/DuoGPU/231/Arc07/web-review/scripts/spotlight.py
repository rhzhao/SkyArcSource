from pathlib import Path
S=Path(__file__).resolve().parent
def revise(f,a,b):
 p=S/f;s=p.read_text();assert s.count(a)==1,(f,a[:60]);p.write_text(s.replace(a,b))
revise('gallery.html','<div class="case-list">@@CASES@@</div>','''<div class="case-summary"><div class="rowhead"><h3>高反差点占了多少？</h3><button data-open-index="uniqueCand">只看 29 组不同画面</button></div>
<p>只看有变化的候选与参照，46 组记录去重后剩 29 组。6 组最大相差 1–3 级，18 组相差 4–31 级。其余 5 组里，每幅只有 1 至 5 个像素达到 32 级。下方同时列出总差点和其中的高反差点。</p>
<div id="five" class="spotlight"></div>
<small>选用 32 级只是为了方便检索。细小亮点在连续飞行中是否能察觉，静态对比无法回答。复画、诊断、跨批和小样均单独记录。</small></div>
<div class="case-list">@@CASES@@</div>''')
revise('home.html','被否决的画面，差在哪里？','被否决的方案，画面差在哪里？')
revise('home.html','<button data-open-index="phone">','<button data-photo-section="casebook">5 组高反差候选</button><button data-open-index="phone">')
revise('home.html','<button data-photo-section="casebook">按方案看淘汰理由</button>','<button data-photo-section="decisionsIndex">按方案看淘汰理由</button>')
revise('gallery.html','<div class="case-list">','<div class="case-list" id="decisionsIndex">')
revise('gallery.html','在原尺寸浏览器中查看 PNG','打开原尺寸 PNG')
revise('gallery.html','保留 001–275，补入 276–403。','保留 001–275，补入 276–403。')
revise('gallery.js',"function resetSheet(k){filter=k;$('sets').value='';$('severity').value='';$('noRepeat').checked=false;","function resetSheet(k){filter=k==='uniqueCand'?'candidate':k;$('sets').value='';$('severity').value='';$('noRepeat').checked=k==='uniqueCand';")
revise('gallery.js',"if(k==='x1map')$(k).open=true;", "if(k==='x1map')$(k).open=true;")
revise('gallery.js',"const homeMonitor=$('stage').parentElement,buttonsRow=","const buttonsRow=")
revise('gallery.js',"let name=a.id","let name=a.id") if False else None
revise('gallery.js',"photoUrl=(a,s)=>imgDir+filename(a,s)", "photoUrl=(a,s)=>imgDir+filename(a,s)")
revise('gallery.js','id===currentPair','id===currentPair') if False else None
revise('build.py',"""gallery=read('gallery.html').replace""","""routes=[a for a in g if a['kind']=='路线' and a['count']]
uniqueRoutes={};[uniqueRoutes.setdefault(a['first'],a)for a in routes]
bright=[a for a in uniqueRoutes.values() if a['at32']]
assert len(routes)==46 and len(uniqueRoutes)==29 and sum(q['peak']<=3 for q in uniqueRoutes.values())==6
assert [(a['id'],a['at32']) for a in bright]==[('003',1),('017',4),('293',4),('296',5),('318',1)]
assert g[26]['single']==752 and g[26]['at8']==23 and g[26]['at32']==0
assert g[270]['at64']==41 and g[292]['at64']==g[295]['at64']==1
gallery=read('gallery.html').replace""")
revise('build.py',"""src=(Q/'prior/index.html').read_text()""","""src=(Q/'prior/index.html').read_text()
five=''.join('<button data-showpair="{0}"><b>{0}　{1}</b><span>共 {2:,} 点</span><strong>{3} 点 ≥ 32 级</strong></button>'.format(a['id'],who,a['count'],a['at32']) for a,who in zip(bright,['切段','切段','白天 V','黄昏 V','断点']))
gallery=replace(gallery,'<div id="five" class="spotlight"></div>','<div id="five" class="spotlight">'+five+'</div>')""")
revise('build.py',"""'near','casebook','photoBrowser','x1map'""","""'near','casebook','photoBrowser','x1map','decisionsIndex'""")
revise('build.py',"""'data-pre'""","""'data-pre'""") if False else None
revise('build.py',"""src=replace(src,"INJECT_DATA_HERE",j(data))""","""src=replace(src,"INJECT_DATA_HERE",j(data))""")
revise('styles.css','#stage[data-mode=both] #iL{border-right:1px solid #fff}','#stage[data-mode=both] #iL{border-right:0}')
revise('gallery.js',"""if(!canFile)return;
 const loads=""","""if(!canFile)return;
 const loads=""")
revise('near.js','6 点中最大差 2 级。铺面上的变化即使放大也不容易辨别。','6 点中 5 点只差 1 级。铺面上的变化放大后也很难辨别。')
revise('near.js','近楼窗格右图比左图更暗。峰值 44 级，原图的楼体边缘仍连续。','近楼窗格右图比左图更暗。两边楼体的边缘仍连续。')
revise('near.js','图中最强点在 (589, 1148)。峰值只有 15 级，同帧左下的路面也有微差。','最强点在 (589, 1148)。同帧左下的路面也有微差。')
revise('near.js','旧 F · 相同绘制重画','旧 F · 同一帧重画')
revise('closeups.html','满幅 255 级。','通道值范围为 0–255。')
revise('closeups.html','if(location.protocol===\'file:\')','if(/^(file|https?):$/.test(location.protocol))')
revise('regress.mjs'," $('resetFilters').click();$('noRepeat').click();", """ hit('[data-open-index=uniqueCand]');c($('found').textContent==='29 组 · 29 组不同','29 distinct');
 c(finds('#five button').map(x=>x.dataset.showpair).join(',')==='003,017,293,296,318','peak slots');
 $('resetFilters').click();$('noRepeat').click();""")

