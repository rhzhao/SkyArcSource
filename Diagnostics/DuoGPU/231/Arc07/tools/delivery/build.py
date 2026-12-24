"""One self-contained data page, absolute file URLs for the original PNG and source roots."""
from six import *
from more import extra
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote
baseDir=Path(__file__).resolve().parent
def source(name):return read(baseDir/name).decode()
def build():
 a,m=read_init();r,t=last()
 for name in ('closure-check.json','png-check.log','build-replay.log','git-before.sha','git-after.sha','verification.md','page-qa.json'):
  p=D/'archive'/name
  if p.exists(): read(p)
 for src in sorted(baseDir.iterdir()):
  if src.is_file()and src.suffix in ('.py','.js','.html','.md','.mjs'):read(src)
 e=a['extra'];e['links']=sources()
 e['stages221']=[]
 for v in rows(read(E/'historical-221.csv')):
  if v['group']not in ('splitStage','fSpecific','fStageNoise')or v['window']!='old'or v['stratum']!='all'or v['metric']not in ('main_f','gpu'):continue
  assert int(v['poses'])==int(v['n'])==66
  e['stages221'].append([v['contrast'],int(v['period']),v['metric'],float(v['delta_pose_median_ms']),int(v['positive_poses']),float(v['pair1_pose_median_ms']),float(v['pair2_pose_median_ms'])])
 assert len(e['stages221'])==len({tuple(v[:3])for v in e['stages221']})==12
 attach(e,m,r)
 surface(e,m,r,t)
 extra(a)
 e['finding']='同一份旧 F 在 Mac 第 575 帧第一次出图与后三次相差 333 个主色像素。最大通道差达到 132 级。其他批次的法线和玻璃记录无法说明这批差点的原因。下一步只优先查旧 F 自己的重画稳定性。'
 e['normal']='N 与 N′ 内部合计 237 个位置的局部坐标相同，但横向或纵向导数发生变化。返回法线、纹理足迹也变了。只有 6 处颜色同时变化，另有 3 处颜色变化没有立面记录。C 只比较表面编号，F 没有记录。'
 linklist=[('真机复算与热态修订','jobs/E2/r3/report.md'),('工具的使用边界','jobs/E1/errata/report.md'),('采集复审','review/e1-v9-neon/report.md'),('第六轮首审','review/norm6-neon/report.md'),('第六轮答复','tools/n6final/report.md'),('表面重建','jobs/X1/r6/report.md'),('空间反例','jobs/D1/r6/report.md')]
 for label,fn in [('第六轮结论','maclab/round6-close.md'),('末轮独立复审','review/n6final-neon/report.md'),('参照勘误','tools/loc6v2/report.md'),('勘误复核','review/loc6v2-neon/report.md'),('汇总核验','archive/verification.md')]:
  if (D/fn).exists():linklist.append((label,fn))
 e['links'].append(('复核与更正',[(k,(D/p).as_uri())for k,p in linklist]))
 for name,items in e['links']:
  assert items
  for _,url in items:
   path0=unquote(urlsplit(url).path)
   f=Path(path0)if url.startswith('file:')else P/path0
   assert f.is_file()and f.resolve()==f, f
   if f.is_relative_to(D):read(f)
 for k,row in enumerate(a['gallery'],1):
  assert int(row['id'])==k
  for side in ('L','R'):
   f=I/(row['id']+'-'+side+'.png')
   assert f.is_file()and f.resolve()==f
 assert len(a['gallery'])==275 and len(e['motion'])==240
 assert len(e['detail'])==9
 return a
def emit(a):
 tpl=source('index.in.html')
 def change(needle,rep):
  nonlocal tpl
  assert tpl.count(needle)==1,needle
  tpl=tpl.replace(needle,rep)
 change('旧 F 不动相机','第四轮实验 i02 使用旧 F，不动相机')
 change('双深度和倒影相同','双深度和平面反射图相同')
 change('第 10 趟硬件轨迹','第 10 次启动 · 硬件轨迹')
 change("ordinary:'回到 A'","ordinary:'无参启动 A'")
 change('默认 A 没有在本批参加计时。','默认 A 没有在本批参加计时。最后一次确认是 02:59 的无参启动。')
 change('老城仍降到约 33.70 帧','老城只有约 33.70 FPS')
 change('按机位和像素坐标去重。空白','按机位和像素坐标去重。机位列只列主色改变的帧号。空白')
 change('同一帧为什么会变','同一帧，哪里变了')
 marker='<div class="card"><div class="rowhead"><h3>第 558 帧'
 change(marker,source('scatter.in.html')+'\n'+marker)
 change('<div id="normalText" class="notice spaced"></div>',"""<div id="normalText" class="notice spaced"></div>
<details><summary>查看 9 个主色差点 · 每组内比较</summary><div id="n9" class="spaced"></div>
<p class="hint">变化遍次从 1 起，差值为该次减其余三次。第 558 帧的 (321, 726) 是材质 0，在两块玻璃之外。第 524 帧的 3 个位置没有立面记录，最大差值 118 级不能归到导数。第 575 帧没有在这两批记录中出现旧 F 的那批大差点。</p></details>
<details><summary>为什么不直接用相邻像素推算法线</summary>
<p>237 个位置中，87 处仅横向导数改变，83 处仅纵向改变，67 处两向改变。合计 304 个方向都跨过可见三角形的边。对应 89 个有变化的 2×2 屏幕块，邻点的局部位置稳定。</p>
<p>其中 262 个方向跨过同一个原始面内部的对角线，邻点相减只能匹配两套实录中的一套。其余 42 个方向跨不同原面，两套均不匹配。直接相减无法替代本次实录。记录的是函数刚返回的法线，此后部分材质还可能把它翻转。</p>
<p class="hint">以上是 Mac 离屏观察。没有读取 GPU 辅助线程、最终指令或者同次反射射线。未取得手机上的同类记录。</p></details>""")
 change('@@EXTRA@@',source('extras.in.html'))
 change('@@EXTRAJS@@',source('extras.js'))
 change("const surf=e.surface;",source('scatter.js')+"\nconst surf=e.surface;")
 change("style=\"grid-template-columns:76px minmax(0,1fr) 94px\"","style=\"grid-template-columns:64px minmax(0,1fr) 105px\"")
 change("d.ledger.map(r=>[t0(r.name),r.start.slice(11,19),r.name==='10-trace'?'独立录制':labels[r.mode]||'普通无参'","d.ledger.map(r=>[t0(r.name),r.start.slice(11,19),r.name==='10-trace'?'独立录制':r.name==='11-ordinary'?'普通无参':labels[r.mode]")
 change('@@DATA@@',json.dumps(a,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c'))
 return tpl
class Safety(HTMLParser):
 def __init__(self):
  super().__init__();self.ids=set();self.paths=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if 'id'in d:
   assert d['id']not in self.ids
   self.ids.add(d['id'])
  for k in ('src','href'):
   if k in d:
    url=urlsplit(d[k])
    assert url.scheme in ('','file')
    self.paths.append(P/unquote(url.path))
def check(doc,is_final):
 safe=Safety();safe.feed(doc)
 bad=set(re.findall(r"\$\('([a-zA-Z0-9_]+)'\)",doc))-safe.ids
 assert bad=={'pin'}or not bad,bad
 for f in safe.paths:
  if not is_final and f.name=='report.md':continue
  assert f.is_file(),f
 js=doc.rsplit('<script>',1)[1].split('</script>')[0]
 subprocess.run(['node','--check'],input=js.encode(),check=True)
 assert 'eval('not in js and 'fetch('not in js and 'xmlhttprequest'not in js.lower()
 print('Verified JS and',len(safe.ids),'ids',len(safe.paths),'static links')
if __name__=='__main__':
 assert sys.argv[1:]in ([],['final'])
 final=len(sys.argv)==2
 a=build();doc=emit(a);check(doc,final)
 if final:
  output(P/'index.html',doc.encode())
  output(E/'report-inputs.sha256',''.join(f'{v}  {k}\n'for k,v in sorted(seen.items())).encode())
 else:
  (D/'tmp/display.html').write_text(doc)
 print('html bytes',len(doc.encode()),'sources',len(seen))
