from pathlib import Path
import csv,os,hashlib,json,collections,re
Q=Path(__file__).resolve().parents[1];T=Q/'stage';P=Path(os.environ['P']);D=Q.parent;A=Q/'qa';E=T/'evidence'
def h(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def load(n):return json.loads((A/(n+'.json')).read_text())
b,r,c,g=map(load,['pre5','reg5','cards5','enriched'])
assert b['passed'] and r['passed'] and c['passed'] and not b['errors']
assert b['hash']==r['hash']==h(T/'index.html')==h(A/'no-files/index.html')
assert c['hash']==h(T/'closeups.html')
assert b['short']==3 and b['static']==806 and len(g)==403
for key,log in [('file','wk6'),('inline','wk6-alone')]:
 run=b['runs'][key]; assert len(run['rows'])==403 and run['thumbnails']==806 and run['sheets']==34
 wk=json.loads((A/(log+'.log')).read_text().split('pass: ')[1])
 assert wk==dict(count=806,nspots=394,nsheets=806,pages=34,embeddedOnly=key=='inline')
 assert sum(row['windows'] for row in run['rows'])==394
assert 'pass: 96' in (A/'wk6-near.log').read_text() and 'pass: 806' in (A/'wk6-static.log').read_text()
assert all(x['count']==144 for x in c['runs'])
with (E/'photo-browser.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow('id L_png R_png full_w full_h file_L_decoded_w file_R_decoded_w embedded_L_decoded_w embedded_R_decoded_w gallery_page gallery_L_slot gallery_R_slot changed peak peak_x peak_y dense_x dense_y decoded_detail_views_per_mode browser_result'.split())
 for i,(a,l,m) in enumerate(zip(g,b['runs']['file']['rows'],b['runs']['inline']['rows'])):
  k=a['id'];assert l['id']==m['id']==k and l['valid']==m['valid']==2 and l['windows']==m['windows']
  assert l['left']==l['right']==a['width'] and 0<m['left']==m['right']<=a['width']
  coords=[*a['points'][a['peakIndex']][:2],*a['points'][a['denseIndex']][:2]] if a['count'] else ['']*4
  w.writerow([k,'originals/'+k+'-L.png','originals/'+k+'-R.png',a['width'],a['height'],l['left'],l['right'],m['left'],m['right'],i//12+1,2*(i%12)+1,2*(i%12)+2,a['count'],a['peak'],*coords,l['windows'],'PASS'])
cont=[a for a in g if a['count'] and a['kind']=='路线'];unique={a['first']for a in cont}
cand=[a for a in g if a['id']in unique]
assert len(cont)==46 and len(cand)==29 and all(a['kind']=='路线' for a in cand)
assert [a['id'] for a in cand if a['peak']>=32]==['003','017','293','296','318']
assert sorted(collections.Counter('a'if a['peak']<4 else'b'if a['peak']<32 else'c' for a in cand).values())==[5,6,18]
assert sum(1 for a in g if a['count'])==125 and sum(1 for a in g[:270]if a['count'])==17
assert all(a['first']<=a['id'] for a in g)
q=f'''# Arc07 截图核验

2026 年 12 月 21 日　·　[打开交互图证]({P}/index.html#blind)　·　[12 组原色局部]({P}/closeups.html)　·　[全部缩略图]({P}/photos.html)　·　[逐组加载记录]({P}/evidence/photo-browser.csv)

**403 组的左右图都已核验。** 原 001–275 及左右顺序保持不变，补入 276–403。806 是按展示位置计数。解码颜色相同的截图可能复用于多组，按像素内容共有 254 幅不同画面。仅使用既有读回文件和历史实机 PNG。未生成替代画面，未追加试飞。

## 怎样看原色

1. 在“图证”选择编号。先不勾选标记，用拖动、左右单图或并排查看整幅。要看实际像素大小，选择“大图”里的原始像素，或直接打开同编号的 L 和 R 两个 PNG。
2. 再看“最强差点”和“最密区域”。前者取单通道绝对差最大处，后者滑动 32 × 32 像素窗口找差点最多的区域，在其中选靠近中心的一个差点。两个位置重合时只列一次。默认保持原色，放大按最近邻显示。坐标从左上角的 (0, 0) 开始。
3. 主网页优先读取相邻 originals 文件夹的完整 PNG。若只传了 HTML 或查看器拒绝加载外部文件，页面使用内嵌全景预览与 65 × 51 原色局部，状态栏会说明。缩小的全景只用来定位。没有原图的其他坐标以两侧原始 RGB 色块及数值呈现。打开全部原分辨率图片和明细文件需要保留交付目录。禁用脚本也可直接打开静态图册。
4. 盲审文字按画面左右观察。带符号的 RGBA 差按页面和 CSV 标明的减法顺序，左侧可能是候选。例如 027 左图 FT 减右图 F 的最强点红通道为 77 − 96 = −19，从左向右看则增亮 19 级。方向相反时不能把描述套给另一张图。

## 逐图显示检查

| 检查范围 | 结果 |
| --- | --- |
| Chrome 1240 像素宽，完整文件夹 | 左右原图 806/806，局部显示 394/394，34 页缩略图 806/806 |
| Chrome 390 像素宽，强制内嵌 | 左右预览 806/806，局部显示 394/394，34 页缩略图 806/806 |
| Mac WebKit 1220 像素宽，完整文件夹 | 左右原图 806/806，局部显示 394/394，34 页缩略图 806/806 |
| Mac WebKit 390 像素宽，主页面单独复制到无图片目录 | 左右预览 806/806，局部显示 394/394，34 页缩略图 806/806 |
| 静态图册与摘要 | 两个引擎各解码图册 806 张，Chrome 另验摘要 3 张 |
| 独立局部对照页 | 12 个编号均核对。Chrome 检查 360、390、728、1240 四种宽度及 4、8、16 倍放大。WebKit 窄屏检查 96 次图像显示 |
| 图片数据 | 核对 806 个 PNG 与原始来源及摘要。296 块去重后内嵌局部逐像素比对原图，均一致。无一组出现透明度差异 |

逐组加载记录由 Chrome 的两轮检查产生。核对编号、文件链接、解码后的实际宽度、可见尺寸、图源和缩略图次序，验证放大坐标、中心点颜色与切换。局部显示按左右两侧、每个不同的目标坐标计次，跨图对复用的区块会重复计数。图册页码和对应位置按未筛选时每页 12 组、从 1 起算。WebKit 另以本地文件方式独立跑完全表。手机宽度只验证布局，未直接操作 iPhone。没有通过网络服务测试。

[Chrome 逐图日志]({A}/pre5.json)　·　[交互回归]({A}/reg5.json)　·　[独立页]({A}/cards5.json)　·　[WebKit 目录]({A}/wk6.log)　·　[单文件]({A}/wk6-alone.log)　·　[静态目录]({A}/wk6-static.log)　·　[原色局部]({A}/wk6-near.log)　·　[文件与区块检查]({A}/assets5.log)

复核通过的第 4 版保存在工作目录。整理逐组记录时发现 15 组预览的左右分辨率不同，已使共用同一图片的所有对照采用相同缩略尺寸。第 5 版相对复核版只替换了内嵌全景的 WebP 数据，原图、原色局部、编号、数值、逻辑、样式和说明相同。[两版比对]({A}/verify-sizes.log)显示 355 组为 320 × 225，45 组为 520 × 366，3 组为 128 × 96。上表是对第 5 版重新检查的结果。

## 样本与限制

- 353 组 Mac 离屏画面，47 组历史 iPhone 截图，另有 3 组 128 × 96 的代理小样。手机截图来自 221、223、225、228、229、230。231 手机采集以性能为主，没有这批候选对应的手机成对截图。Mac 同帧复画不能证明手机上发生了闪烁。
- 001–270 沿用原盲审范围，17 组不同、253 组相同。271–275 是原定位图。276–403 专门补入失败案例、相关对照和重试。共 125 组有差异、278 组相同。按两张图的解码数据去重，不区分左右顺序，剩 234 组，其中 102 组不同。12 组与首次展示的左右顺序相反。重复图对保留各自的实验记录，图样相同不能认定原因相同。
- 125 组不同包含候选与参照 46 组、同版本复画 68 组、诊断干扰 4 组、跨批对照 4 组，以及流送、基线检查和代理小样各 1 组。它们的用途不同，不能相加计算玩家遇到错误的概率。仅凭差点占比或峰值无法推断人的感知阈值。
- 颜色按 8 位通道值计。一个像素任一 RGBA 通道改变才算一个差点，多通道同时改变仍只计一点。峰值取四通道绝对差的最大值。≥8、≥32 和 ≥64 数量相互包含。独立页的条形按互斥档位统计。32 级只用于筛查显眼局部，未当作画质合格线。
- 对 313、315、316、317 四组高密度探针，统计来自所有像素。界面和逐点 CSV 保留按扫描顺序均布的 1,024 个位置并加入峰值与密集处，重合时合并。其余组逐点保留。四份 NPZ 文件含全部变化位置及两侧颜色。
- 271–274 的白天标签依据[第六轮记录]({D}/maclab/round6-close.md)，275 依据[第五轮记录]({D}/maclab/round5-close.md)。314、315 是黄昏第 5 个机位，文件名为全时段序列中的 19.png。316 使用 P 探针。317 的 I 保留查表并禁写计数，见[启动记录](/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225/12-inert-day/launch.log)中的 flags=1、control=2。早期记录中将它写作关表的说明在此更正，原始意见留存。
- X1 的 1,287 个坐标是 9,781 个入选点中发生材质细分支变化的位置。网页以分支示意图单列。这个数字不能代表最终屏幕的差点。没有把模拟图或其他设备的截图当作实测照片。

## 原始记录与复核

[编号及方案]({P}/evidence/photo-index.csv)　·　[原图来源及摘要]({P}/evidence/all-photos.csv)　·　[逐组统计]({P}/evidence/photo-differences.csv)　·　[逐点颜色]({P}/evidence/photo-points.csv)　·　[三份观察]({P}/evidence/review-403.csv)　·　[X1 分支位置]({P}/evidence/x1-branch-locations.csv)

[313 全量]({P}/evidence/probe-313-all.npz)　·　[315 全量]({P}/evidence/probe-315-all.npz)　·　[316 全量]({P}/evidence/probe-316-all.npz)　·　[317 全量]({P}/evidence/probe-317-all.npz)

[轮廓]({Q}/review/G1/report.md)　·　[反射与阴影]({Q}/review/G2/report.md)　·　[连续性]({Q}/review/G3/report.md)　·　[独立抽查 52 组]({Q}/review/06/report.md)　·　[逐项修订]({Q}/qa/response06.md)'''
if (Q/'review/06-final/report.md').is_file():q+=f'　·　[复核意见]({Q}/review/06-final/report.md)'
q+='\n\n网页与原始截图的内容摘要分别写在交付目录的 SHA256SUMS 以及 all-photos.csv 中。以下为此次显示检查所用网页版本。\n\n'
for f in ('index.html','summary.html','photos.html','closeups.html'):
 q+=f'- {f}  `{h(T/f)}`\n'
(E/'photo-verification.md').write_text(q)


original=(Q/'prior/report.md').read_text()
assert original.count('## 先看结论')==original.count('## 6　小组、复核和移交')==1
header=f'''**截图增补版**　已补 128 组，现有 403 组。建议从[12 组原色对照]({P}/closeups.html)开始，或看[全部截图]({P}/photos.html)、[5 组高反差候选]({P}/index.html#casebook)和[图片核验记录]({P}/evidence/photo-verification.md)。原有速度结论保持不变。

'''
intro=f'''### 5.1　这些差异在原图上有多明显

**严格同图检查可以检出肉眼很难辨别的差异。** 候选与参照之间有变动的 46 组，按左右两幅的像素内容去重后有 29 组。其中 6 组峰值为 1–3 级，18 组为 4–31 级。其余 5 组各只有 1–5 个像素至少一个通道改变了 32 级或更多。以 8 位通道 0–255 计，32 级便于查找局部，不能当作感知阈值。另有同版复画和探针干扰的样本，这些与候选分开统计。

下表中的每个编号都可打开同机位左右对照。先看整幅，再切换最强点和最密处。最大通道差与改变的像素总数回答不同的问题。把单点放大 16 倍有利于定位，也会放大对其视觉影响的直觉。

| 图证 | 左图与右图 | 来源 | 差点 / 占整幅 | 峰值 | ≥32 级的点 | 怎样判断 |
| --- | --- | --- | ---: | ---: | ---: | --- |
'''
notes={
3:'按地块切段，绝大多数变化很轻。与 318 的最强点坐标相同。',
11:'6 点中 5 点仅差 1 级，最大只差 2 级。停止原因是严格同图要求。',
17:'窗格有局部反差，周围楼体轮廓仍连续。',
27:'东岸窗带。752 点只差 1 级，23 点达到 8 级，未见整片消失。',
271:'旧 F 自己重画。左翼下的屋檐从暖白变蓝灰，有 41 点达到 64 级。',
272:'与 271 相同两遍的后处理结果。变化范围扩大，不能重复归责给候选。',
279:'228 FB 的玻璃窗带出现微差，峰值低于 16。',
293:'建筑裁剪。白天窗格同一点变亮，仍不能确定有漏楼。',
296:'同一机位的黄昏窗格在相同位置变暗。白天与黄昏各自对照。',
312:'未加探针的版本与 A 同图，搁置是因为实飞变慢。',
313:'写入计数的诊断版。与 312 对读，大面积变化不能用来评价普通版本。',
316:'带计数的 P 版，与下一组使用同机位。',
317:'诊断库保留查表且禁写计数，右图仍与 316 相同。单凭这组无法确定原因。',
318:'仅增加一个断点。换缓冲及偏移仍出现相同图样。',
333:'X2 第 550 帧首次回放的 7 个点。三次重试没重现此处变化。',
343:'同轨重试的另一机位。该机位旧 F 也有波动，位置不同。',
388:'同版法线记录重画。三个点里一个变亮很多，缺少对应的立面记录。'}
for n,line in notes.items():
 a=g[n-1];k=a['id'];pc=100*a['count']/(a['width']*a['height'])
 intro+=f"| [{k}]({P}/index.html#pair-{k}) | {a['left']} / {a['right']} | {a['platform']} · {a['period']} | {a['count']:,} / {pc:.5f}% | {a['peak']} | {a['at32']:,} | {line} |\n"
intro+=f'''
**怎样区分真实画质问题和研究中的拒绝条件。** 011 的变化极小，271 的反差更大却来自同一版本的两次重画。312 同图也没有获得速度优势。313 受到诊断代码影响。这四种情况需要分别判断。静帧无法单独证明可见闪烁，也不能确定具体哪个硬件步骤造成差异。原始记录和补充图保留了正反两方面的样本。

[403 组方案和机位]({P}/evidence/photo-index.csv)　·　[806 张截图来源]({P}/evidence/all-photos.csv)　·　[逐组统计]({P}/evidence/photo-differences.csv)　·　[逐点坐标及 RGB]({P}/evidence/photo-points.csv)　·　[三组观察对读]({P}/evidence/review-403.csv)　·　[逐组显示记录]({P}/evidence/photo-browser.csv)

这次只整理归档。新增截图来自以往手机测试和 Mac 离屏记录，没有把桌面复画当作 231 真机画面。X1 的分支位置仅以[示意图]({P}/index.html#x1map)展示。四组密集探针的完整像素差异、采样方式、显示核验及限制详见[核验说明]({P}/evidence/photo-verification.md)。

'''
document=original.replace('## 先看结论',header+'## 先看结论').replace('[550 张图的原路径和摘要]','[首批 550 张图的原路径和摘要]').replace('## 6　小组、复核和移交',intro+'## 6　小组、复核和移交')
(T/'report.md').write_text(document)
for md in [E/'photo-verification.md',T/'report.md']:
 paths=re.findall(r'\]\(([^)]+)\)',md.read_text())
 for path in paths:
  path=Path(path.split('#')[0])
  if path.is_relative_to(P):path=T/path.relative_to(P)
  assert path.is_file(),path
 print('verified',len(paths),'local links in',md.name)
print('403 matched full and embedded sizes. HTML digest',h(T/'index.html'))

