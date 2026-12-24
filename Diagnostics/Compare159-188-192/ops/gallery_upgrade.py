from pathlib import Path
p=Path('gallery.html');s=p.read_text()
def sub(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a))
 s=s.replace(a,b)
sub('id="sun"','id="sun"')
sub('<nav><a href="#scenes">','<nav><a href="Report.html">测试报告</a><a href="#scenes">')
sub('<div id="cards"></div>','<div id="cards"></div><div id="aux" class="c"></div>')
sub("涂装","涂装") if False else None
sub('海拔 ','机体海拔 ')
sub('159 原生图需要缩放，只在本页适配。','159 原生按同视角放大，原始 PNG 未改。补测可在下方拉帘中选取。')
sub('按同一视角对齐至','各图按画幅对齐至')
sub('同光照 42 段','同太阳 42 段')
sub('落日改暮光','落日改暮光')
sub('原生保留 2112 长边上限。','原生保留 2112 长边上限。另测等分辨率，不计入下表。')
sub('<section id="diff">','<section id="diff">')
sub('<div class="wide"><div id="wipe"', '''<div class="c" id="shortcuts"></div><p class="hint sub" id="explain"></p>
<div class="wide"><div id="wipe"''')
sub('<a href="Report.md">完整报告</a>', '<a href="Report.html">图文报告</a><a href="Report.md">文字报告</a><a href="data/matched-performance.csv">159 同分辨率补测</a><a href="data/repeat.csv">复拍差异</a>')
sub('</style>','''#aux,#shortcuts{margin:12px 0 8px;gap:7px 14px}#shortcuts button{font-size:13px;min-height:32px;padding:5px 10px}#aux{font-size:13px}#aux span{color:var(--mut)}#aux span:not(:first-child){margin-left:10px} #explain{margin:7px 0}.badge{max-width:48%}@media(max-width:620px){#aux span:not(:first-child){margin-left:0}.badge{font-size:11px;padding:3px 5px}} </style>''')
sub("for(let id of ['one','two'])labels.forEach((s,i)=>$(id).add(option(i,s)));","""const compareLabels=[...labels,'159 等分辨率补测',...labels.map(x=>x+' 复拍')];
const extra=(i,n)=>i===6?'matched/159/native/'+pad(n)+'.png':i>6?'repeats/'+variants[i-7]+'/'+pad(n)+'.png':link(i,n);
for(let id of ['one','two'])compareLabels.forEach((s,i)=>$(id).add(option(i,s)));
const presets=[['原生 188 / 192',0,2],['均衡 159 / 192',4,5],['192 两档',2,5],['等像素 159 / 188',6,0],['等像素 159 / 192',6,2],['192 原生复拍',2,9]];
fill('shortcuts',presets.map(([title,l,r])=>tab(title,()=>{$('one').value=l;$('two').value=r;pair()},false)));
""")
sub("});fill('cards',list);","""});fill('cards',list);
 $('aux').innerHTML='<span>'+idx+'　同分辨率</span><a target="_blank" href="'+extra(6,n)+'">159 补测原图 ↗</a><span>复拍</span>'+labels.map((lab,k)=>'<a target="_blank" href="'+extra(k+7,n)+'">'+lab+' ↗</a>').join('');
""")
sub("$('plateLink').href=sheet(['near','middle','far'][z],state.n);","if(z>=0)$('plateLink').href=sheet(['near','middle','far'][z],state.n);else $('plateLink').removeAttribute('href');")
sub("$('la').src=link(i,state.n);$('rb').src=link(j,state.n);$('badgeL').textContent=idx+' · '+labels[i];$('badgeR').textContent=idx+' · '+labels[j];","""$('la').src=extra(i,state.n);$('rb').src=extra(j,state.n);$('badgeL').textContent=idx+' · '+compareLabels[i];$('badgeR').textContent=idx+' · '+compareLabels[j];
 [...$('shortcuts').children].forEach((el,k)=>el.classList.toggle('active',presets[k][1]===i&&presets[k][2]===j));
 let notes=[];
 if(i===6||j===6)notes.push('159 补测按 2853×2007 直出，保留原有光追与倒影规则，不计入六组正式结果。');
 if(i>=7||j>=7)notes.push('复拍来自独立启动，用于检查同一位置的差异能否重现。');
 if(state.n>=29&&state.n<=42&&[2,5,9,12].includes(i)!==[2,5,9,12].includes(j))notes.push('左、右图太阳高度不同。');
 $('explain').textContent=notes.join(' ');
""")
sub('两项同时改变版本和画质，仅作视觉对照','该组合供目视对照，未单列全图像素差')
sub("load(clamp(Number(new URL(location.href).searchParams.get('id'))||7,1,56));","""const args=new URL(location.href).searchParams;
state.zone=clamp(parseInt(args.get('zone')??'1',10)||0,0,2);
load(clamp(parseInt(args.get('id'),10)||7,1,56));""")
sub("太阳直射和投影。","太阳直射和相应投影。")
p.write_text(s)
p=Path('gallery.py');s=p.read_text()
s=s.replace("if '--final' in sys.argv:", """if (parent/'matched-pixels.csv').exists():
 for r in rows('matched-pixels'):
  k=str(keys.index(r['right']))+'-6'
  a['pixels'][r['id']][k]=subset(r,'mae gt8 peak resize sun_changed')
if '--final' in sys.argv:""")
s=s.replace('len(t)==9','len(t)==11').replace(" print('Verified 336 PNGs, 336 previews, 224 plates, 504 image comparisons')",""" for name,key_,n in [('matched-originals','path',56),('repeats-index','image',336)]:
  assert len(rows(name))==n
  for r in rows(name):
   p=B/r[key_]
   assert p.stem==r['id'] and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
 print('Verified 336 PNGs, 336 previews, 224 plates, 504 image comparisons plus 56 controls and 336 repeats')""")
p.write_text(s)
