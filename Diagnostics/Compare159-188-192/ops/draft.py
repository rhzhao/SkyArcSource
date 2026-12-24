"""Publish results only from validated captures. The two unmatched full timing runs are never in table.csv."""
from equal import *
finish='--final' in sys.argv
files=lambda name:read(B/'data'/(name+'.csv'))
rs=files('table')
rows={(r['build'],r['mode'],r['run'],r['subset']):r for r in rs}
for sample in files('exact'):
 rows[tuple(sample[k] for k in ('build','mode','run','subset'))]['fps']=sample['fps_exact']
closing=('192','native','closing','all') in rows and ('192','balanced','closing','all') in rows
if finish:assert closing and len(rs)==8*7
names={'native':'原生','balanced':'均衡'}
def number(n,k=2):
 return f'{float(n):.{k}f}'
def table(headers,data):
 out=['| '+' | '.join(headers)+' |','|'+('---|'*len(headers))]
 for l in data:
  assert len(l)==len(headers)
  out.append('| '+' | '.join(str(n) for n in l)+' |')
 return '\n'.join(out)
def klist(runs):
 return [(str(v),m,run) for m in names for v in runs for run in ['run1']]
primary=klist(vers)
retest=[('192',m,'closing') for m in ('balanced','native')] if closing else []
def title(v,m,run):return v+' '+names[m]+('复测' if run=='closing' else '')
def getrow(k,g):return rows[(*k,g)]
def cell(k,g,f='fps',n=2):return number(getrow(k,g)[f],n)
def report_board(allkeys):
 return table(['版本与画质','白天','黄昏','落日 / 暮光','夜间','全 56 段','同光照 42 段'],[[title(*k)]+[cell(k,g) for g in ('1','2','3','4','all','same-sun')] for k in allkeys])
def lows(allkeys):
 lines=[]
 for k in allkeys:
  y=getrow(k,'all')
  lines.append([title(*k),f"{int(y['frames']):,}",cell(k,'all','p95',1),cell(k,'all','p99',1),y['worst_1s']+' · '+y['low_shots'].replace('/', ' / '),cell(k,'all','over_33ms_pct',1)+'%',cell(k,'all','gpu_gap_med_ms',1),cell(k,'all','allocated_peak_measured_mib',0)+' / '+cell(k,'all','allocated_peak_all_mib',0)])
 return table(['版本与画质','正式帧','P95','P99','最慢一秒 · 图号','超过 33.5 ms','GPU 完成间隔','峰值 MiB'],lines)
def proportions():
 ratio=[]
 combos=[('188/native','188/balanced'),('159/native','159/balanced'),('192/native','192/balanced'),('159/matched','188/native'),('188/balanced','159/balanced')]
 for a,b in combos:
  def lab(arm):
   v,m=arm.split('/')
   return v+' '+names.get(m,'等尺寸')
  r=[lab(a)+' ↔ '+lab(b)]
  for t in ('整图','近','中','远'):
   data=files('image-summary' if t=='整图' else 'crops-summary')
   rr,=[s for s in data if (s['left'],s['right'],s['zone'],s['subset'])==(a,b,t,'same-sun')]
   r.append(number(rr['gt8_pct'])+'%')
  ratio.append(r)
 return table(['同光照 42 图','整图','近景取样','中景取样','远景取样'],ratio)
def gpu_table():
 stg=files('counter-summary')
 sun=files('stages')
 cover=files('coverage')
 stg_sun=files('closing-stages') if closing else []
 sm=files('matched-stages')
 ls=[]
 for v,m,f in primary+retest+[('159','native','full')]:
  label=('hot' if v=='192' and f=='run1' else f)
  def row(lst):
   return next(b for b in lst if (b['build'],b['mode'],b['run'],b['subset'])==(v,m,label,'same-sun'))
  a=row(stg);cov=row(cover)
  u=next(b for b in (stg_sun if label=='closing' else sm if label=='full' else sun) if (b['build'],b['mode'],b['key'],b['subset'])==(v,m,'sun','same-sun'))
  ls.append([title(v,m,f) if label!='full' else '159 等尺寸']+[number(a[y]) for y in ('main_v_med','main_f_med','mirror_v_med','mirror_f_med')]+[number(u['fragment_med_ms']),number(cov['median_overlap']),number(a['span_med'])])
 return table(['版本与画质','主顶点','主片元','倒影顶点','倒影片元','机身日影片元','阶段重叠','总跨度'],ls)
def route_table():
 stages=files('legs')
 if closing:repeat=files('closing-legs')
 rows=[]
 for i in ('03','06','07','11','14','17','20','21','25','28','34','42','48','49','54','56'):
  rr=[r for r in stages if r['id']==i and r['mode']=='balanced']
  def cf(v,g):
   x,=[r for r in g if r['build']==str(v) and r['id']==i and r['mode']=='balanced']
   return number(x['fps'],1)+' / '+x['worst_1s']
  rows.append(['['+i+' · '+rr[0]['scene']+'](index.html?id='+i+'#scenes)']+[cf(v,rr) for v in vers]+([cf(192,repeat)] if closing else []))
 return table(['均衡 · FPS / 最慢一秒','188','159','192']+(['192 复测'] if closing else []),rows)
def gains(m):
 return [100*(float(rows['192',m,r,'same-sun']['fps'])/float(rows['188',m,'run1','same-sun']['fps'])-1) for r in ['run1']+(['closing'] if closing else [])]
def headline(m):
 z=gains(m);return '、'.join(f'{x:+.1f}%' for x in z)
def paired_table():
 data=files('paired')
 rows=[]
 for m in ('native','balanced'):
  for tag in ('run1','closing'):
   sub=[r for r in data if (r['mode'],r['reference'],r['to_192'],r['subset'])==(m,'188',tag,'same-sun')]
   if not sub:continue
   s,=sub
   rows.append([names[m]+('首测' if tag=='run1' else '复测'),s['fps_greater'],s['worst_better'],s['worst_same'],s['span_lower'],s['main_f_lower']])
 return table(['192 对 188 · 各 42 段','平均帧率更高','最慢一秒更高','最慢一秒相同','固定机位跨度更低','主片元更快'],rows)
def gain_note():
 if not closing:return ''
 n,b=(gains(m)[1] for m in names)
 ref=files('closing-check')
 a=next(x for x in ref if x['mode']=='native' and x['subset']=='same-sun')
 cp=getrow(('192','balanced','closing'),'all');np_=getrow(('192','native','closing'),'all')
 msg=''
 if b>0:msg+='两趟均衡的方向一致。'
 else:msg+='均衡首测的优势在反序复测中未重现。'
 msg+=f"192 原生同光照复测相对自身首测变化 {float(a['repeat_delta_pct']):+.1f}%。"
 if np_['heat2']==np_['frames'] and cp['heat2']==cp['frames']:msg+='复测两档全部正式帧都处在热状态 2。'
 return msg
def plate(idx,z,title):
 k={'near':0,'middle':1,'far':2}[z]
 return f'**{idx} · {title}**\n\n[![{idx} · {title}](compare/{z}/{idx}.jpg)](index.html?id={idx}&zone={k}#region)'
def imdata():
 return table(['版本','主画面原生','平面倒影原生','均衡输入','均衡倒影','均衡输出'],[
 ['188','2853 × 2007','1427 × 1004','1536 × 1081','768 × 541','2853 × 2007'],
 ['159','2112 × 1484','704 × 495','1536 × 1081','768 × 541','2853 × 2007'],
 ['192','2853 × 2007','1427 × 1004','1536 × 1081','768 × 541','2853 × 2007']])
def common_retest():
 data=[r for r in files('sensitivity') if r['run']=='closing2' and r['subset']=='same-sun']
 if finish:assert len(data)==1
 return ('，重飞 '+number(data[0]['fps'])+' FPS') if data else ''
def pulse_result():
 if not closing:return ''
 data=files('closing-mach')
 a=[(m,i,max([r for r in data if r['mode']==m and r['id']==i],key=lambda r:float(r['mean_gap_ms']))['second']) for m in names for i in ids[13::14]]
 n=sum(r[2]=='8' for r in a)
 return '192 复测中，8 次跨音速的峰值也全部落在这一秒。' if n==8 else f'192 复测中的 8 次跨音速有 {n} 次出现在同一秒。'
def summary():
 ret=report_board(retest) if closing else ''
 return f"""# iPhone Duo 上的三版 SkyArc

[同机位六图对照](index.html)　·　[06 与 40 投影复算](shadows.html)　·　[互动性能图](chart.html)　·　[全航段上屏数据](data/legs.csv)　·　[原图索引](data/originals.csv)　·　[数据字段说明](data/README.md)

**飞行首选 192 均衡，检查建筑和岸线细节时用 192 原生。** 192 均衡首测和复测分别为 31.11 和 30.44 FPS，首测的 32 个城区相关航段 27.31 FPS，白天城区拉升只有 18.99 FPS。即使均值过了 30，56 段里也只有 17 段能让最慢一秒达到 30 帧，复测为 14 段。

**均衡的优势在复测中重现，原生的优势没有重现。** 把第三时段单独列出后，用其余 42 个航段对比 188。192 均衡两次都在全部 42 段领先，合计分别快 13.1% 和 11.5%。192 原生首测在 42 段都领先，复测仅 1 段领先，合计从快 25.6% 变为慢 6.4%。原生只用通用着色器库，飞行表现对测试次序和设备状态敏感。

**最明显的画面变化有两次。** 159 到 188，住宅旁的长影缩短，水面、窗格、桥影和林下明暗改变。188 到 192，第三时段的低太阳落日换成暮光。其余三个时段的城市与山海外观极接近。三版均衡都损失细栏杆、窗横框和远处灯点。

> 159 使用归档源码重建，仅为对照增加了航线、采样和独立的等尺寸开关。原生档仍按旧版长边上限输出，只有 188 和 192 像素数的 54.7%。三版均衡的尺寸相同。第三时段保留原机位，192 的直射日光已关闭，不能把这一段的全部速度变化算作优化。

## 四时段帧率

同一部 iPhone Duo，A20 Pro，飞行画面，光追开启，原航线默认晴朗天气。01–14 白天，15–28 黄昏，29–42 在 159 和 188 为落日、在 192 为暮光，43–56 夜间。每格为实测上屏 FPS，按段内间隔数和经过时间合并。最后一列只合并 01–28 和 43–56。

{report_board(primary)}

**192 两档反序复测。** 首轮按 192、188、159 的次序完成三版采集。恢复 192 后，将该版连续飞行的顺序从原生在前改成均衡在前。静态计数单独运行。两次有效结果分别保留。

{ret}

在相同光照定义的 42 段中，两趟 192 相对 188，**均衡为 {headline('balanced')}，原生为 {headline('native')}**。{gain_note()}188 和 159 的两档主测试各跑了一趟。

{paired_table()}

Opus 5.5 发现原生飞行和静态计时指向不同，Astra 6.3 独立复算了上屏间隔。两者在首测数值与风险上相符。**原生档没有选择 D、N 专用库。** 192 原生首测的首段有 189 个正式帧处在热状态 1，后面为 2。六组其余正式帧均为 2。192 自身的 56 机位静态 GPU 跨度中位数，原生从较凉时 31.55 ms 变为热态 61.89 ms，均衡从 16.78 变为 23.58 ms。相同热级也不能保证相同频率。反序复测能检验顺序敏感性，缺少交替重跑的 188 以及芯片频率、功耗记录，不能给原生改动指定固定提速幅度。

[独立复算](data/exact.csv) · [同编号配对](data/paired.csv) · [逐段配对与热级](data/paired-legs.csv) · [首测与复测区间](data/closing-check.csv) · [各批次采集次序](data/runs.csv)

## 帧间隔与卡顿

P95、P99 与相邻 GPU 完成间隔中位数单位为毫秒。最慢一秒列保留所有并列机位。峰值一栏依次是正式计时窗内、含预热与切时段的 Metal 分配峰值，不能当作整个进程的内存。

{lows(primary+retest)}

**跨音速问题重现最稳定。** 14、28、42、56 四段按飞行时钟逐秒分箱，六组共 24 次，平均上屏间隔最大的整秒全部是第 8 到 9 秒，马赫数中位值约 1.03–1.04。192 均衡首测的白天从 5–7 秒平均 48.2 ms 增至 7–9 秒 56.3 ms，随后两秒回落到 49.6 ms。凝结云是明确的排查对象。现有数据没有单独关闭它，不足以把尖峰全算在云上。整秒分箱与表中的滑动一秒起点不同。{pulse_result()}

**192 原生反序第一趟另有一次严重停顿。** 12 号海城全景 8 帧、13 号开头 2 帧没有上屏时间戳。12 号相邻 GPU 完成间隔中位数为 217.0 ms，峰值 272.4 ms。掉戳时既有地块流送帧，也有无流送帧。13 号缺首帧，不补零、不拼段，该趟不算正式帧率。上表复测取重新完整飞行的整趟。异常保留在[缺失记录](data/excluded.csv)及[原始数据](unscored/192-native-closing/flight.csv)，不能由后一次成功掩盖。

**不拼接缺帧的交叉检查。** 只取所有原生运行都记录完整、光照相同的 38 段，统一排除 12、13、14、28 及第三时段。188 为 17.80 FPS，159 按原上限为 22.59 FPS，等尺寸为 16.54 与 16.28 FPS。192 首测为 22.28 FPS，异常趟保留下来的同一批航段为 16.56 FPS{common_retest()}。这样仍有明显波动。该子集是事后排障用，单独列出，不替代完整正式成绩。[共同航段](data/sensitivity.csv) · [所有原生批次 GPU 间隔](data/native-gaps.csv)

**159 均衡的 39 号异常只在首轮出现。** 同一部手机重飞第三时段 14 段后，39 从 14.27 FPS、最慢一秒 6 帧回到 33.07 FPS、21 帧。超过 100 ms 的上屏间隔从 10 个降到 0 个。两趟系统热级都为 2，不能据单次结果判定远景恒慢。首轮仍留在上表。

**城区白天与黄昏负担仍重。** 192 均衡的 32 段城区合计首测 27.31 FPS，复测 26.68 FPS。 对比住宅 06 / 20、高楼 07 / 21、远景 11 / 25，均衡档的海岛远景明显轻于住宅。48、49 夜间关闭直射之后仍要提交建筑、绘制倒影和计算灯光。下表点击编号可看同段截图。

{route_table()}

[每秒凝结段](data/mach-summary.csv) · [反序跨音速记录](data/closing-mach.csv) · [159 第三时段复飞](data/sunset-retest.csv) · [正式和预热时间窗](data/timing-qc.csv) · [四时段统计](data/table.csv) · [反序逐段记录](data/closing-legs.csv)

## 着色器与调度

下表只取同光照的 42 个机位。每机位先预热一次，再测 8 次。先求机位中位数，再跨机位取中位数。主通道覆盖 42 个机位，平面倒影仅在启用它的 36 个取样，机身日影取 28 个有直射的机位。192 首测列选热状态 2 的专门补拍，较凉时的原始记录也已保留。单位为毫秒。

{gpu_table()}

总跨度从最早阶段开始计到最后阶段结束。阶段重叠取最接近中位跨度的那次实测，计算顶点与片元时间区间同时覆盖的长度。它只能反映两类工作重叠的时间，无法推算寄存器或核心占用率。不同通道可重叠，表中各项不相加。单个机位启用同一通道也不保证内部工作量相同。固定机位分段不含 MetalFX 的完整消耗，飞行 FPS 包含最终呈现。飞行中 GPU 起止跨度还会混入排队和多个在途帧，跨后端优先对比上屏间隔、相邻 GPU 完成间隔及相同职责通道。

- **159** 使用 Swift 宿主、wgpu 和软件求交，建筑以有向包围盒等代理参与遮挡，地形按高程行进。切换时段会重建渲染器。三次切换的相邻 GPU 完成间隔为 1.44–1.69 秒。部分切入预热帧没有上屏时间，不能据此认定屏幕空白了相同时间。
- **188** 使用原生 Metal 和硬件三角形求交，各时段在同一场景切换。夜间均衡只专用化主通道混合建筑。**192** 在均衡硬件光追飞行中，白天和黄昏选择 D，夜间选择 N，暮光和原生档都使用通用库。按帧确定管线，主画面、倒影和光追共用该帧输入。188、192 首测的切换间隔约 20–46 ms。
- **159 到 188** 最大的一项变化在倒影。例如 07 均衡平面倒影片元 30.60 → 5.19 ms，192 为 4.54 ms。159 的主场景包含凝结效果，188 和 192 另设较低分辨率的凝结通道。机身日影的实现也变了。光追嵌在多个着色器内，不能把整个倒影差额归为硬件求交收益。
- **188 到 192** 在均衡首测中，主片元中位数 12.67 → 10.02 ms，倒影片元 4.74 → 4.09 ms。原生档同一组主片元反而是 36.26 → 41.99 ms。192 各时段都驻留一张 3072² 的 RG8 暮光云图，原始纹理约 18 MiB。首测均衡正式窗峰值比 188 增加约 20 MiB，无法独立分摊至纹理或管线。

**准备管线的开销。** 192 均衡首测启动日志中，D 和 N 分别用了 10.66 和 9.20 ms。原生首测也在建场时准备这两套库，分别用了 5.57 和 5.99 ms，但绘制时选通用库。这里测到的是本次启动中管线就绪所需时间，不能外推首次安装、缓存为空时的编译成本。

**住宅与高楼的差别。** 在 20 黄昏住宅，188 均衡的主片元用时 32.30 ms，192 首次为 29.04 ms，复测 19.73 ms。相应倒影片元却是 8.81、10.27、6.61 ms，两次结果方向不同，无法认定倒影在此处稳定提速或退化。21 黄昏高楼对应的倒影是 5.96、5.57、3.81 ms。11 和 25 远景在该机位没有平面倒影通道。不能用它们的低成本替代市区的指标。

**CPU 与 GPU 排队。** 192 均衡首测的编码中位数为 1.12 ms，取可绘制表面等待的 P95 为 49.43 ms，GPU 完成间隔 P95 为 51.92 ms。复测分别为 1.12、50.65、{cell(('192','balanced','closing'),'all','gpu_gap_p95_ms') if closing else '…'} ms。等待与 GPU 完成节奏接近，瓶颈更符合 GPU 端积压。缺少同一帧的芯片频率与功率，不能拆出热降速对每项工作的影响。

[07 时间线](index.html?id=07#timeTitle) · [逐段顶点与片元](data/passes.csv) · [GPU 时间戳](data/timeline.csv) · [阶段重叠](data/coverage.csv) · [热级与跨度](data/counter-summary.csv) · [库准备耗时](data/setup.csv) · [时段交界](data/switches.csv)
"""
def sights():
 return f"""
## 近景、中景与远景

[逐机位查看 56 组六图](index.html#scenes) · [07 近中远差异表](index.html?id=07#regional) · [逐张观察记录](data/observations.csv) · [各取样框位置](data/roi.json)

以下六图均为**上排原生、下排均衡，从左到右 188、159、192**。点击可打开对应编号的同步放大。先看 06 的窗户与草地，再看 07 的幕墙，最后看 08 水中的桥影。画面中的近、中、远按对象取样，每处 414 × 278 像素，未用深度缓冲划界。

{plate('06','near','近景住宅。先看上排窗户横框，再看楼左侧草地和台阶')}

- **模型和道路。** 三版绿屋、屋顶设施、围栏、石板路都在。三版均衡的上层窗横框都很难分辨，48 夜间仍可复现。159 的大片斜影从屋脚延伸到草地，另外两版该处明显亮。02 路口和 16 停车场的车位细线在均衡下合并，19 厂房、27 草地的影形也有变化。没有看到道路改线或整片房屋消失。
- **树木。** 08、22 的树冠位置、树群边界与高低分布相近。159 林下出现分叉暗块，188 与 192 边缘更柔，均衡还会合并枝叶间的小空隙。159 的解析树冠索引在后两版换成 1536² 叶片深度图，说明投影路径确有改变。没有逐树的命中记录可追溯每一条阴影。

{plate('07','middle','中景弧形幕墙。比较橙色斜向高光、横向栏杆和玻璃分隔线')}

- **幕墙和玻璃。** 159 在楼左侧有成片橙色斜纹，188 与 192 能分开更多明暗相间的栏杆与窗面。等尺寸直出后，07 这块 115,092 像素的区域里，159 对 188 仍有 54,904 个像素相差超过 8 级。不能只用分辨率解释，也不能据此认定楼体结构改了。21 黄昏同角度仍能看到差别。
- **夜灯和反射。** Opus 5.5 提到 49 的窗灯疏密可能变了，Astra 6.3 把主要变化定位到码头。等尺寸复核时，49 同一幕墙取样框只有 105 个像素超过 8 级。均衡整图的 15,999 个差异像素里，14,443 个在码头近水区域。证据更支持灯影由成团变得细碎。06 远岸红楼和倒影在 159 中反而更饱和、成块，不能笼统说新版反射全面优于旧版。

{plate('08','far','远景桥墩与水面。沿桥墩底部看细碎暗点')}

- **桥影和波纹。** 08、22 的桥墩帽在三版都能找到，受光决定它是否显眼。159 桥下反射较平滑，188、192 的影子和倒影附近有更多离散暗点。07 临港海面在 159 中网格状浪纹更突出。01 的机身轮廓、涂装和尾喷口接近，浪花局部差异也可能受到采样相位影响，静图不足以判断运动闪烁。
- **山体和海岸。** 09、23 的积雪边界、山脊折线和远山轮廓能逐一对上。11、25 的岛岬、林带、礁岸位置一致，岸边明暗和水线细纹更容易区分版本。13、27、55 的远楼窗列和道路标线在均衡下更容易粘连。三版没有可确认的大范围换模或重做海岸线证据。[11 海岛远景](index.html?id=11&zone=2#region) · [25 黄昏岸线](index.html?id=25&zone=1#region) · [55 夜间天际线](index.html?id=55&zone=2#region)
- **岩壁亮线。** 在 [09](index.html?id=09&subject=falls#region)、[23](index.html?id=23&subject=falls#region)、[37](index.html?id=37&subject=falls#region) 的瀑布旁，Astra 标出的细线与网格小片水面位置相合。离线复算得到 76 个露出点，水面比岩壁沿视线近约 0.195 m（中位数）。23 在 192 原生中比左右各 5 像素处的平均值高约 58 级。51 夜间对比消失。尚无证据说明这条水面是作者刻意保留的细流。[水面点位](data/waterfall-rays.csv) · [局部亮度](data/waterfall.csv)

{plate('24','near','黄昏高山湖面。翼面和水面分开观察')}

- **湖水。** 10、24、38 均衡下，159 对 188 的整图差异像素占 40.32%、61.37%、63.69%。24 均衡的 162 × 32 翼面内部三版像素相同，邻近纯水区域中，159 与 188 的 88,596 个像素却有 88,331 个超过 8 级，159 明显更暗。188 把湖面受影时的两个底色系数从 0.26、0.115 改为 0.46、0.24，降低了反射亮度对曝光的依赖，并扩大了山湖细分适用的时段。静图不能分解每项改动的贡献。

{plate('35','near','同一个港口，159 和 188 为落日，192 为暮光')}

- **第三时段。** 159 和 188 太阳中心位于约 +4.73°，192 为约 −2.1°。29 的日面与海面金色碎光、34 的长影、35 楼间的橙色直射亮带在 192 消失，天空和双层云在玻璃、水体中仍有反射，码头水色更偏灰蓝。39 岩面暖色勾边减弱。全 14 图中 188 对 192 的差异像素占原生 70.42%、均衡 71.66%。这是整套光照变化。
- **夜间。** 43–56 两档都未发现 188 和 192 有稳定的整片换色或增删灯光。树冠、路灯及岸线定位不变，暗部太接近黑位的水纹不作优劣排序。[49 比码头灯影](index.html?id=49&zone=0&pair=3&zoom=1#diff)

### 哪里损失了细节

在 0–255 的 RGB 原值中，只要任一通道的绝对差超过 8 就计一次。每一对统计 42 张同光照原图，三个取样列各 4,833,864 像素。表中百分比衡量变化覆盖率，不能换算成损失了多少画质。159 的旧版原生仅在对照时以 Lanczos 3 缩放，原 PNG 不变。

{proportions()}

这些机位中，**切档后中景差异覆盖率最高**。192 的中景比近、远两组多约 3–4 个百分点。159 原生放大后与 188 比，整图占比 14.02%，换成 159 等尺寸直出为 6.01%。尺寸解释了相当一部分表观差异，反射缓冲和着色路径依然不同。

**再把 159 自己的尺寸对齐。** 将 159 等尺寸直出和同版均衡对照，整图占比降至 10.90%，近、中、远分别为 15.17%、18.33%、14.68%，与 188 和 192 两档之间的覆盖率接近。三版均衡都在高频窗格与细线处表现出相似的局限。159 用同一着色器、只换直出尺寸和相应的倒影尺寸，整图已可产生 9.21% 的差异。各项差异会重叠，不能用百分比相减来分配原因。[159 两档同尺寸拉帘](index.html?id=06&pair=8&zone=0&zoom=1#diff) · [整图](data/aligned-159.csv) · [取样框](data/aligned-crops-159.csv)

**188 对 192 的微差复核。** 白天、黄昏和夜间共 42 个同编号机位，每档 240,490,782 个像素。首拍超过 8 级的原生有 1,665 个，均衡有 38 个。要求首、复拍同一像素都超过 8 级，并且各版自比不超过 2 级后，保留原生 1,665 个，均衡 15 个。前者有 123 个超过 32 级，后者为零。07、21 分别占原生 976、391 个。两图的峰值都在 (2018, 1412)，[07 原图对照](index.html?id=07&pair=0&zoom=1#diff) 可按「查看首拍最大差异处」定位。这些是稀疏、可重现的像素变化。仍需时序数据才能判断移动时是否闪烁。

[整图统计](data/image-summary.csv) · [近中远汇总](data/crops-summary.csv) · [逐像素差异计数](data/pixels.csv) · [等尺寸细节](data/matched-crops.csv) · [版本内自比](data/self.csv) · [交叉复拍](data/repeat-summary.csv)

## 两处投影的证据

[06 住宅](shadows.html?id=06) 和 [40 港湾](shadows.html?id=40) 可以逐点核对。这里用归档几何、原机位、光线偏移、太阳方向、遮挡高度上界及距离渐隐在 CPU 上复算，再和两档手机原图对齐。补层试算没有写进手机版，单点推演不等于读取硬件逐射线真值。

**06　有些阴影确实可能被裁掉了。** 3,795 个接收点中，旧盒遮住而手机三角形未遮的有 2,205 个。补回第 2 类细节后，这些点全部再次命中。拆成 1,798 个草地接收点和 407 个建筑或庭院铺装接收点，188 相对 159 等尺寸直出的 RGB 三通道均值分别高 48.64 和 82.19 级。两种模型都未命中的 1,590 个点，亮度差中位数为 0。

旧版遮挡盒也有遗漏。补层还会在盒外新增 83 个遮挡点，扩大抽样窗后合计 1,305 个。全图直接加回这一类会达到 6,183,619 个三角形，超过手机 5,800,000 的上限。更有针对性的候选是优先保留能把影子投到近处道路、庭院和草地的屋檐或外轮廓。

**40　旧版确有过宽的直边投影。** 1,256 个「盒命中、手机三角形未命中」的点中，1,062 个即使加回全部候选层也没碰到三角形。另 194 个会重新命中，属不同问题。按各自预测的边缘，在 131 列内搜索亮度跳变超过 1.5 级且偏差不超过 1 像素的暗边，159 直出与均衡均有 131 列吻合旧盒，188 为 125、110 列吻合三角形。阈值改到 3 级时，188 只剩 42、66 列，边缘更弱。在两种方法都命中的 9,622 个位置中，按 RGB 三通道均值计，188 比 159 亮 8 级以上的有 968 个（等尺寸直出）和 1,043 个（均衡）。水面材质和反射也会影响亮度。192 这里已是暮光，不用它检验落日投影。

[遮挡分组](data/shadow.csv) · [草地与铺装拆分](data/shadow-receivers.csv) · [按各自轮廓找边](data/shadow-edges-both.csv) · [高度与衰减复算](data/shadow-extended.csv) · [独立复审意见](reviews/neon-shadow.md)
"""
def more():
 layout=imdata()
 return f"""
## 样本、版本与边界

{layout}

- **相机与玩法。** 三版使用同一地图、同一晴朗预设、14 条预设航线和四个固定时段。测试为飞行视角，未测地图界面。相机离机体中心 36 m，垂直视场角 43°。每段位置、机位海拔、航向、俯仰和滚转可在[看图页](index.html#scenes)逐项查看。336 组定点参数逐字段一致，截图读数均无待加载地块。连续飞行按真实经过时间推进，运动更新为 120 Hz，帧率不同导致采样瞬间不同。对照运动方程，主测最大位置差不超过 1.806 m，角度差不超过 0.0055°。[位姿](data/poses.csv) · [飞行轨迹核对](data/tracks.csv)
- **时间窗。** 每组分别执行静帧、分段计数和完整连续飞行。六组共 336 航段、48,890 个正式帧，首轮 GPU 分段记录 14,528 条。仅在每段飞行时钟到达 0 后计算该段内的相邻上屏间隔，排除预热和跨段间隙。首测与复测分开。P95 取按间隔从小到大排序后第 ⌈0.95 n⌉ 项。最慢一秒从每个上屏时刻向后取完整一秒，统计开头不含、结尾包含的上屏次数。正式窗内上屏时间戳均递增，缺失为零。另用 CSV 原始上屏时间戳的整数计数独立复算，避免先取整 FPS 再二次舍入。预热缺戳另列，不能从这里推断点进游戏的总等待时间。
- **版本身份。** 188、192 使用归档发布程序。159 的原包没有这套统一采样，使用 159 归档源码、159.1 航线补丁和本次原生采样、计数、复拍与独立等尺寸开关。159 的着色器、世界源码、图形资产、地图和场景样本共 236 项与归档哈希一致。仅定拍和分段前额外等待地块，连续飞行保留原流送。159 未取到可绘制表面的次数可能被少记，编码和 HUD 计时边界也不同，不横比这些字段。[输入清单](data/input-digests.csv) · [159 文件核对](data/inputs-159.csv) · [采样补丁](data/159-compare.patch)
- **159 等尺寸直出。** 另采 56 张 2853 × 2007 直出图和分段，倒影保持 951 × 669。两次连续飞行分别缺少 5 个上屏戳（28、42）和 3 个（14、28、42）。缺戳都在跨音速段内部，各段首尾时刻完整。仅计算可确认间隔的下界和缺失帧全上屏的上界，两趟全程范围约 14.303–14.317 和 14.156–14.165 FPS。这是同一段首尾下的条件估计，不纳入六组计分，不补帧，也不推算它的 P95 或最慢一秒。[范围](data/matched-bound.csv) · [缺戳明细](data/excluded.csv) · [未计分原始记录](data/unscored.csv)
- **世界与缓存。** 三版归档中的图形资产、地图、场景样本共 181 项哈希一致。生成规则大体沿用，地表实际细分、光追代理和阴影烘焙分开检查。188、192 均记录 23 页城市、12,659,018 个城市三角形、4,315,648 个地形三角形。地形和城区硬件求交集合为 4,947,196 个三角形。光栅细节和光追覆盖范围不等同，树影另算。机身日影在有直射时均为 512²。2048² 的城区深度后备路径在本轮光追配置下不启用。本轮没有替换生产资产、发布新版或开启试验代理。[共享资产](data/assets.csv) · [几何与代理审查](reviews/fable-geometry.md)
- **动态边界。** 159 切换时段重建场景，188、192 可复用静态几何、命中表和加速结构。飞机使用独立的代理网格。树、路面铺装和流送的近景地块没有完整进入同一套求交几何，不能期待倒影中每处细节都与主视图等精度。192 的树影键区分时段、中心、驻留块和专用化选择，暮光不用旧落日投影，天空、环境反射等需按新时段计算。源码层面核对了同帧资源选择与过期地块丢弃，未向真机注入拆建任务、过期回写或透明材质变化。不能据静帧或 GPU 时间线断言动态一致性或运动画质已经通过。
- **手机状态。** 设备原为 192。以同一应用标识原位覆盖，安装号顺序为 193（188）、194（159 采样版）、195（恢复 192）。每次已核对安装号。195 表示重新签名的安装序号，渲染程序取自 192 归档。没有卸载应用，未逐条打开私人存档核验。[安装与摘要](data/installs.csv) · [收尾回读](data/readback.json)

## 复审与材料

**判断优先级。** 若要继续优化，第一项是固定相位对照 14、28、42、56 的凝结采样与上屏间隔。第二项是在 06、20 的草地与铺装接收面上按轮廓补回必要遮挡，并复核 40 的过宽暗边。第三项是 07、21、49 的窗框、桥影和水面反射时序。每项需要在同一时段、同一图号下单独测量，防止将几何、反射材质和热状态的变化混到一起。

| 核查方向 | Opus 5.5 | Astra 6.3 |
|---|---|---|
| 画面 | [13 个重点机位](reviews/opus-visual.md) | [楼宇、道路与树木](reviews/astra-city.md) · [山体、海岸与机身](reviews/astra-terrain.md) · [反射与四时段光影](reviews/astra-light.md) |
| 性能 | [飞行与固定机位](reviews/opus-performance.md) | [独立复算六组上屏与分段](reviews/astra-performance.md) |
| 采样与源码 | [着色器选库](reviews/opus-scheduling.md) · [159 接入复审](reviews/opus-capture.md) | [逐段结果与误差边界](reviews/astra-performance.md) |

各份原审查记录保留当时已知条件。早期记录的 159 原生缺采样、估算尺寸和 188 原生缺日志问题已由最终采集补齐。159 原生实际输出 2112 × 1484，188 原生也已回读硬件光追几何。反序复测、06 和 40 的分层重算、等尺寸补测采用本报告的后续数据。

- [原始截图 336 张](data/originals.csv) · [独立复拍 336 张](data/repeats-index.csv) · [159 等尺寸 56 张](data/matched-originals.csv) · [单独保留的预热 28 张](data/cold.csv)
- [全部 756 张 PNG 的路径、尺寸及哈希](data/all-png.csv) · [机位缩览与原图目录](index.html#catalog) · [静帧核验与哈希](data/photo-qc.csv) · [原始计时文件索引](data/telemetry-index.csv) · [反序运行记录](data/closing-runs.csv) · [审查文件索引](data/reviews.csv)

保留整个目录即可离线使用。六组原图和独立复拍均以 01–56 对应固定航段，原图不加字、不压成 JPEG。六格图、预览和像素取样表另存。
"""
if __name__=='__main__':
 text=summary()+sights()+more()
 if finish:
    for k in primary+retest:assert int(getrow(k,'all')['missing'])==0
    assert sum(int(getrow(k,'all')['frames']) for k in primary)==48890
    assert sum(int(getrow(k,'all')['heat1']) for k in primary)==189
    assert len(files('photo-qc'))==728
    assert sum(int(t['measurements']) for t in files('counter-check') if t['run']==('hot' if t['build']=='192' else 'run1'))==14528
    assert json.loads((B/'data/readback.json').read_text())['installed_build']==195
    assert len(files('installs'))==3
    out=B/'Report.md'
 else:out=D/'tmp/Report-draft.md'
 out.write_text(text)
 print(out,len(text))
