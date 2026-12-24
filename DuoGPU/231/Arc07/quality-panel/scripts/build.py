import base64,csv,hashlib,os,json,zipfile,zlib,shutil,sys
from pathlib import Path
q=Path(os.environ['Q']);out=Path(os.environ['OUT']);src=q/'scripts'
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def read(f):return (src/f).read_text()
deck=json.loads((q/'private/meta.json').read_text())
info={
'F219':['219 F · 老城初稿','老城早期材质改写。同一版本内比 A，不能与后来修订的 F 混用。'],
'P1B':['P1B · 函数常量','完整逻辑不变，只改变编译入口。变化能复现，适合查编译差异。'],
'FT':['229 FT · 固定材质分支','按材质类别移去预期不会执行的代码。三道题与 FH 共图，不能用它们区分两种写法。'],
'FH':['229 FH · 细分编号','在 FT 上再细分四类材质。这批图里 FT 与 FH 画面相同，不能据此选出其中一版。'],
'FB':['228 FB · 合并分支','把分开的材质判断合并。东岸保留一对独立画面，另两对与 FT 等共图。'],
'GS':['219 G / GS、221 GS · 玻璃','在玻璃相关路径改写或拆分。五对样本的两侧原图在这些版本中分别相同。只有日景子集也和 FT、FH 共图。'],
'X2':['X2 · 片上延迟求值','先保存可见表面，再计算材质。这里看后处理输出。同一实现自己也会波动，不能断定差异全由此改动引起。'],
'TILE':['TILE · 地块切段','保持顺序，按地块拆开绘制。局部差点需要在运动中复看。'],
'D3':['D3 · 单断点','只在第 7 页分开一次绘制。这是定位用的实验，只有一处机位，与 TILE 部分差点重合。'],
'V':['221 V · 画外裁剪','跳过部分画外建筑。日昏都要查窗面和轮廓。接受观感也不能证明反射来源、遮挡或光追命中正确。']}
assert len(deck)==24
assert [z['id'] for z in deck]==['%02d'%i for i in range(1,25)]
pub=[];allfiles=[]
for x in deck:
 p={k:x[k] for k in ['raw','w','h','id','sha']}
 p['sizes']=[];p['crc']=[]
 for f,sha in zip(p['raw'],p['sha']):
  data=(out/f).read_bytes();assert hashlib.sha256(data).hexdigest()==sha
  p['sizes'].append(len(data));p['crc'].append(zlib.crc32(data));allfiles.append(f)
 pub.append(p)
key=compact(dict(deck=deck,info={k:dict(short=t,after=m) for k,(t,m) in info.items()}))
deck_id=hashlib.sha256((compact(pub)+compact([[d[k] for k in ('id','kind','origin','target','groups')] for d in deck])).encode()).hexdigest()[:10]
(q/'private/deck-id').write_text(deck_id)
def page():
 html=read('shell.html').replace('__CSS__',read('review.css')).replace('__PUBLIC__',compact(pub)).replace('__KEY__',base64.b64encode(key.encode()).decode()).replace('__ID__',deck_id).replace('__JS__',read('ballot.js')+'\n'+read('results.js'))
 (out/'index.html').write_text(html)
 print(deck_id,len(html))
page()
if (src/'plan.html').is_file():
 (out/'plan.html').write_text(read('plan.html'))
if 'pack' in sys.argv:
 with zipfile.ZipFile(out/'Arc07-24.zip','w',compression=zipfile.ZIP_STORED) as z:
  for f in allfiles+['index.html','plan.html']:z.write(out/f,f)
 with zipfile.ZipFile(out/'Arc07-24.zip') as z:
  assert z.namelist()==allfiles+['index.html','plan.html'] and z.testzip() is None
 print('48 exact pngs zip ok')

