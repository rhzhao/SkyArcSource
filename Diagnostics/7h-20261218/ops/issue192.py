from pathlib import Path as P
import os,hashlib,csv,re,shutil,collections,json
ssd=P(os.environ['SSD']); h=P(os.environ['H']); d=ssd/'Deliveries/0.10.20'; b=P('bench/render020').resolve()
ledger=h/'results/final-192';r=h/'release'
read=lambda f:list(csv.DictReader(f.open()))
def sha(f):
 m=hashlib.sha256()
 with f.open('rb') as fp:
  for part in iter(lambda:fp.read(1024**2),b''):m.update(part)
 return m.hexdigest()
p=b/'Results.md';s=p.read_text()
s=s.replace("两次 [启动一]","[第一趟启动]").replace("、[启动二]","和 [第二趟启动]")
s=s.replace('各记录 13,159、13,454 行。','分别记录 13,159、13,454 行，计时窗内分别有 10,597、10,813 帧。')
x=(h/'ops/handover-last.md').read_text()
if x not in s:s=s.rstrip()+'\n\n'+x
if p.read_text()!=s:p.write_text(s)
f=d/'Report.md'
head="""# SkyArc · 0.10.20 Build 192 交付报告

**iPhone Duo 已恢复完整画质版 192。两趟长测的城区平均为 25.88 和 26.44 FPS，最慢一秒为 8 和 16 帧。平均 45 FPS 和最慢一秒 30 帧的目标均未达成。** 两趟最稳定复现的卡顿出现在穿越马赫 1 时。白天与黄昏的城区仍是持续负担最重的部分。

[两趟城区图表](City.html)　[56 张真机原图、界面与暮光参照](Images.md)　[逐段结果](Data/routes.csv)　[分时段汇总](Data/summary.csv)　[下一轮优先表](Data/priority.csv)　[Mac 正式包](SkyArc-A1-0.10.20-b192-Mac.zip)

## 交付决策

|状态|范围与依据|回退与限制|
|---|---|---|
|采用|恢复 158 飞行界面、回放接管、仪表和天气控制。第三时段改为暮光，地平线下约 2.1°，地图固定高云和局部波状中云|保留四个槽位。外屏比对通过，实机展开、多指和触感待验|
|采用|白天和黄昏使用用户确认的 D。191 同包 11 和 25 远景主批分别增加 10.21 和 10.64 FPS|校验或编译失败退回通用库。06 和 20 倒影片元仍有退化，07 有少量临水差异|
|采用|iOS 夜间用独立的 N，48、49、54 首轮分别增加 5.86、5.06、4.10 FPS。192 夜间 14 张与 191 的 N 相同|先退回原夜间城镇路径，再退通用库。未在手机强制触发编译失败|
|保留通用路径|暮光实测的 B 在 35、42 有画面风险，部分机位有效组不足|暮光关闭太阳直射和相应投影，保留天空环境光、接触暗部、局部灯光和水面与玻璃反射|
|撤回|同步预加载、额外树木裁剪、重复的地形专用化、未验证净收益的手写 MSL 和 Rust-GPU 变体|继续异步加载，保留原采样和完整效果。删除整类绘制只用于归因|
|仅限试验|动态缓存与代理通过合成场景重算。真实地图的全套限制下没有可安全替换的对象|保持完整网格与光追几何。透明材质、实例变化和在途资源仍待验证|

表中的 FPS 增量来自 191 同一应用内的交错测量，不能叠加为 192 的整版收益。报告末尾列出两次正式长测、逐项复验、清理回执和后续顺序。数据目录中的 release.csv 将图号映射到正式原图和每趟原始逐帧文件。实验数据用 trials.csv 查看各机位和热级，再用 pairs.csv 追溯来源。外部路径需要挂载 SkyArcStorage。

"""
def absolute(t,folder):
 return re.sub(r'\]\(([^)]+)\)',lambda m:'](<'+str((folder/m[1].strip('<>')).resolve())+'>)',t)
f.write_text(absolute(head,d)+absolute(s.replace('# SkyArc 0.10.20 · 7 小时优化记录','## 7 小时优化记录',1),b))
data=d/'Data'; data.mkdir(exist_ok=True)
for origin,names in [(r/'audit192','summary routes continuous cuts'),(r/'rank192','priority'),(r/'bins192','phase second'),(ledger,'images entry pairs trials release')]:
 for name in names.split():
  src=origin/(name+'.csv'); dest=data/src.name
  if not dest.exists():shutil.copyfile(src,dest)
  assert sha(src)==sha(dest)
for file in (f,d/'Images.md',p,b/'impact.md'):
 targets=re.findall(r'\]\(([^)]+)\)',file.read_text()); missing=[a for a in targets if not (file.parent/a.strip('<>')).exists()]
 print(file.name,'links',len(targets),'missing',missing)
 assert not missing
release=read(data/'release.csv');photos=[x for x in release if x['mode']=='photos']
imglinks=re.findall(r'\]\(<([^>]+)>\)',(d/'Images.md').read_text())
assert [x['id'] for x in photos]==['%02d'%i for i in range(1,57)]
assert imglinks[:56]==[x['image'] for x in photos]
for x in photos:
 q=P(x['image']);assert q.stem==x['id'] and sha(q)==x['image_sha256']
routes=read(data/'routes.csv');assert len(routes)==120
a={(x['id'],x['run']):x for x in release if x['mode']!='photos'}
assert len(a)==120
for x in routes:
 v=a[x['id'],x['run']];assert v['flight']==x['source'] and v['sha256']==x['sha256']
for x in {y['source']:y for y in routes}.values():assert sha(P(x['source']))==x['sha256']
assert sha(d/'SkyArc-A1-0.10.20-b192-Mac.zip')=='aeea1c70fb9404c4efbfa3ae14cdbe4f658eec235554fdc69dd669b590eacacc'
(h/'Report.md').write_text('# SkyArc · 0.10.20 Build 192\n\n[交付报告](<'+str(f)+'>)　[真机图与参照](<'+str(d/'Images.md')+'>)　[两趟汇总](<'+str(data/'summary.csv')+'>)　[校验清单](<'+str(d/'SHA256SUMS')+'>)\n')
files=[q for q in sorted(d.rglob('*')) if q.is_file() and q.name!='SHA256SUMS' and not q.name.startswith('.')]
(d/'SHA256SUMS').write_text(''.join(sha(q)+'  '+str(q.relative_to(d))+'\n' for q in files))
print('matched 56 photos, 120 timing legs, 3 raw timing files,',len(files),'files in delivery manifest')
