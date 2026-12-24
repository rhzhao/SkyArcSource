from pathlib import Path
import json,shutil
S=Path(__file__).resolve().parent;Q=S.parent;A=Q/'qa'
def edit(f,ls):
 p=S/f;s=p.read_text()
 for pat,sub in ls:
  assert pat in s,(pat,f)
  s=s.replace(pat,sub)
 p.write_text(s)
changes=[('有写入的诊断探针明显改变了读回结果。下一对关闭查表后仍是相同的探针画面。','写入诊断数据的 P 版与 A 不同。317 在相同机位禁写计数，仍得到与这里相同的右图。'),('保留探针，关闭查表。右图与上一对的探针图相同，不能用它判断正式效果。','保留诊断库和查表，禁止写计数。启动记录为 flags=1、control=2。右图与 316 的 P 图相同，无法将这些变化指认为正式查表误差。'),('I 探针关表','I 禁写计数')]
edit('plan.py',changes)
for stem in ['plan','gallery']:
 f=A/(stem+'.json');text=f.read_text();before=json.loads(text)
 shutil.copy2(f,A/(stem+'-before06.json'))
 for pat,sub in changes:
  assert text.count(pat)==1
  text=text.replace(pat,sub)
 after=json.loads(text)
 for x,y in zip(before,after):
  assert x['id']==y['id']
  assert x==y or x['id'] in ('316','317') and all(x[k]==y[k] for k in x if k not in ('right','note'))
 f.write_text(text)
edit('near.js',[('758 点','752 点'),('附近另有一处道路色差','同帧左下的路面也有微差'),('近楼窗带局部颜色加深','近楼窗格右图比左图更暗'),('第 550 帧主色差 7 点','550 号机位主色差 7 点'),('第 534 帧窗格','534 号机位窗格'),('与 293 同坐标的窗格，黄昏切换后右图更暗。两个时段单独比较。','与 293 同坐标，此处右图更暗。两个时段单独比较。')])
edit('data.py',[('2:[12,322]','2:[3,17,19,26]'),('[12,280,285,302,308]','[12,280,285,302,308,310]'),('[310,311]','[310,311]'),('related[j]=l','related[j]=sorted(set(related.get(j,[])+l))'),
("walk.append(dict(**info,G1=", "walk.append(dict(**info,delta=a['test']+'-'+('R' if a['test']=='L' else 'L'),reading='原盲审。未明确标明方向时按从左到右读。' if j<=270 else '已知版本观察。按侧别读。',G1="),
("first=a['first'],note=", "first=a['first'],reversed=int(a['uidL']!=g[int(a['first'])-1]['uidL']),note=")])
edit('gallery.html',[('按左右两张的解码内容去重后','按两张图的解码内容去重，忽略左右顺序，'),('<div id="reviewText"','<p id="orientation" class="hint" hidden></p><div id="reviewText"'),('有符号差按图中给出的方向计算。','有符号差按图中给出的方向计算。相同两张图左右对调也只算一组。')])
edit('gallery.js',[
("canFile=location.protocol==='file:'&& !location.search.includes('embedded=1')","canFile=/^(file|https?):$/.test(location.protocol)&&!new URLSearchParams(location.search).has('embedded','1')"),
('function syncUrl(a){',"""function reversedPair(a){return a.first!==a.id&&pic[Number(a.first)-1].uidL!==a.uidL}
function syncUrl(a){"""),
("'同图对首见 '+a.first:''","'同图对首见 '+a.first+(reversedPair(a)?'（左右反序）':''):''"),
("' · 同 '+a.first:''","' · 同 '+a.first+(reversedPair(a)?'（反序）':''):''"),
(" $('reviewText').innerHTML=",""" $('orientation').hidden=!(i<270&&a.count&&a.test==='L');
 $('orientation').textContent='盲审时看图者不知道哪侧是候选。下文未注明方向的增减按从左到右读，上面的 ΔRGBA 是左减右，符号相反。';
 $('reviewText').innerHTML="""),
("['all','全部',a=>true],","['all','全部',a=>true],['diff','全部差异',a=>a.count>0],"),
("filter=k==='diff'?'all':k;$('sets').value='';$('severity').value=k==='diff'?'diff':'';", "filter=k;$('sets').value='';$('severity').value='';"),
("function openPhotoPage(fn){","function openPhotoPage(fn,willSelect=false){"),
("   try{history.pushState(null,'','#blind')}catch{if(location.hash!=='#blind'){window.addEventListener('hashchange',fn,{once:true});location.hash='blind';return}}", "   try{history.pushState(null,'','#blind')}catch{}"),
("   if(!$('iL').hasAttribute('src'))loadPair(currentPair);","   if(!willSelect)loadPair(currentPair,!$('iL').hasAttribute('src'));"),
("focus({preventScroll:true})\n })", "focus({preventScroll:true})\n },true)"),
("if(id<0||id>=pic.length)return;", "if(!Number.isInteger(id)||id<0||id>=pic.length)return;"),
(" if($('blind').hidden||location.hash==='#pair-'+a.id)return;", " if($('blind').hidden||location.hash==='#pair-'+a.id)return;"),
])
edit('build.py',[
('1,3,17,27,95,129,271,272,275,279,293,296,301,312,313,315,318,328,333,343,388','1,3,17,27,271,272,279,293,296,301,312,313,315,318,333,343,388'),
('343,344,345,348]', '343,344,345,346,347,348]'),
('275,365,368,376', '275,365,376'),('349,359,363,364]','349,359,363,364,368]'),('后者不能全部归为额外错误。','后者不能全部归为额外错误。368 是另一个机位的旧 F 对照。'),
('data.update(gallery=g,photos=imgs,clips=clips,x1=load(\'x1\'))',"""data.update(gallery=g,photos=imgs,clips=clips,x1=load('x1'))
data['extra']['links'][0:0]=[
 ['新增图证',[['12 组原色对比','closeups.html'],['全部 806 张','photos.html'],['图证说明和核验','evidence/photo-verification.md'],['浏览器逐号核验','evidence/photo-browser.csv']]],
 ['图证明细',[[title,'evidence/'+filename+'.csv']for title,filename in [('403 组图对','photo-index'),('原图来源和摘要','all-photos'),('逐组计数','photo-differences'),('坐标与差值','photo-points'),('三份观察','review-403'),('X1 分支','x1-branch-locations')]]],
 ['追加复核',[[k+' 原件',(Q/'review'/k/'report.md').as_uri()]for k in ('G1','G2','G3','06')]]
]"""),
('src=replace(src,"let k=location.hash.slice(1);', '''src=replace(src,"function activate(scroll=true){","function activate(scroll=true,explicit){")
src=replace(src,"if(location.hash==='#'+b.dataset.go)activate();else location.hash=b.dataset.go","goSection(b.dataset.go)")
src=replace(src,"window.addEventListener('hashchange',()=>activate());","""function goSection(k){if(location.hash!=='#'+k)try{history.pushState(null,'','#'+k)}catch{}activate(true,k)}
window.addEventListener('hashchange',()=>activate());""")
src=replace(src,"window.addEventListener('hashchange',go,{once:true});location.hash='detail'","goSection('detail');go()")
src=replace(src,"let k=location.hash.slice(1);'''),
('let k=location.hash.slice(1),target=', 'let k=explicit||location.hash.slice(1),section=[\'near\',\'casebook\',\'photoBrowser\',\'x1map\'].includes(k)?k:null,target='),
('if(target&&Number(target[1])>=1&&Number(target[1])<=pic.length)k=', 'if(section||target&&Number(target[1])>=1&&Number(target[1])<=pic.length)k='),
('loadPair(id,id!==currentPair||!$(\'iL\').hasAttribute(\'src\'))}', "loadPair(id,id!==currentPair||!$('iL').hasAttribute('src'));if(section){if(section==='x1map')$(section).open=true;$(section).scrollIntoView({block:'start'});return}}"),
("src=replace(src,'<a href=\"evidence/photo-index.csv\">403 组目录</a>','<a href=\"photos.html\">","src=replace(src,'<a href=\"evidence/photo-index.csv\">403 组目录</a>','<a href=\"closeups.html\">原色局部独立页</a><a href=\"photos.html\">"),
('打开图证 · 403 组</a>　<a style="color:inherit" href="photos.html">','打开图证 · 403 组</a>　<a href="closeups.html">原色局部</a>　<a href="photos.html">'),
('← 返回对照工具</a><h1>', '← 返回对照工具</a>　<a href="closeups.html">12 组原色局部</a><h1>')])

