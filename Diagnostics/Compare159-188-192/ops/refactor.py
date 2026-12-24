from pathlib import Path
def change(name,p,t):
 f=Path(name);s=f.read_text()
 assert s.count(p)==1,p
 f.write_text(s.replace(p,t))
change('draft.py',"closing=('192','native','closing','all')", """for sample in files('exact'):
 rows[tuple(sample[k] for k in ('build','mode','run','subset'))]['fps']=sample['fps_exact']
closing=('192','native','closing','all')""")
change('draft.py','[全航段上屏数据](data/legs.csv)','[互动性能图](chart.html)　·　[全航段上屏数据](data/legs.csv)')
change('draft.py','[同编号配对](data/paired.csv)','[独立复算](data/exact.csv) · [同编号配对](data/paired.csv)')
change('draft.py','[07 时间线](index.html?id=07#timeTitle)',"""**住宅与高楼的差别。** 在 20 黄昏住宅，188 均衡的主片元用时 32.30 ms，192 首次为 29.04 ms，复测 19.73 ms。相应倒影片元却是 8.81、10.27、6.61 ms，两个方向都出现过，无法认定倒影在此处稳定提速或退化。21 黄昏高楼对应的倒影是 5.96、5.57、3.81 ms。11 和 25 远景在该机位没有平面倒影通道。不能用它们的低成本替代市区的指标。

**CPU 与 GPU 排队。** 192 均衡首测的编码中位数为 1.12 ms，取可绘制表面等待的 P95 为 49.43 ms，GPU 完成间隔 P95 为 51.92 ms。复测分别为 1.12、50.65、{cell(('192','balanced','closing'),'all','gpu_gap_p95_ms') if closing else '…'} ms。等待与 GPU 完成节奏接近，瓶颈更符合 GPU 端积压。缺少同一帧的芯片频率与功率，不能拆出热降速对每项工作的影响。

[07 时间线](index.html?id=07#timeTitle)""")
change('draft.py','24 的翼面取样可以完全相同，翼下的湖水却在 159 明显更暗。','24 均衡的 162 × 32 翼面内部三版像素相同，邻近纯水区域中，159 与 188 的 88,596 个像素却有 88,331 个超过 8 级，159 明显更暗。')
change('draft.py','三版没有可确认的大范围换模或重做海岸线证据。','三版没有可确认的大范围换模或重做海岸线证据。[11 海岛远景](index.html?id=11&zone=2#region) · [25 黄昏岸线](index.html?id=25&zone=1#region) · [55 夜间天际线](index.html?id=55&zone=2#region)')
change('draft.py','同一部 iPhone Duo，A20 Pro，飞行画面，光追开启，使用原航线默认晴朗天气。','同一部 iPhone Duo，A20 Pro，飞行画面，光追开启，原航线默认晴朗天气。')
change('draft.py','表中各项不相加。','表中各项不相加。单个机位启用同一通道也不保证内部工作量相同。')
change('draft.py','这些机位中，**画质档切换对中景细节影响最大**。','这些机位中，**切档后中景差异覆盖率最高**。')
change('draft.py','192 的树影键区分时段','飞机使用独立的代理网格。树、路面铺装和流送的近景地块没有完整进入同一套求交几何，不能期待倒影中每处细节都与主视图等精度。192 的树影键区分时段')
change('draft.py','主测的正式时钟均递增，缺失为零。','主测的正式时钟均递增，缺失为零。另用 CSV 原始上屏时间戳的整数计数独立复算，避免先取整 FPS 再二次舍入。')
change('draft.py','159 的未取到 drawable 次数可能被少记','159 未取到可绘制表面的次数可能被少记')
change('draft.py','本轮没有替换生产资产','机身日影在有直射时均为 512²。2048² 的城区深度后备路径在本轮光追配置下不启用。本轮没有替换生产资产')
change('draft.py','所有并列机位。','所有并列机位。')
change('draft.py','**城区白天与黄昏负担仍重。**','**城区白天与黄昏负担仍重。** 192 均衡的 32 段城区合计首测 27.31 FPS，复测 26.68 FPS。')
change('draft.py','[每秒凝结段](data/mach-summary.csv)','[每秒凝结段](data/mach-summary.csv) · [反序跨音速记录](data/closing-mach.csv)')
change('draft.py','[图文','[图文') if False else None
change('gallery.py',"if '--final' in sys.argv:\n assert set(a['extra'])", """for r in rows('exact'):
 k=r['build']+'/'+r['mode']
 obj=a['extra']['closing-'+r['mode']]['performance'] if r['run']=='closing' else a['perf'][k]
 obj[r['subset']]['fps']=float(r['fps_exact'])
if '--final' in sys.argv:
 assert set(a['extra'])""")
change('gallery.html','<a href="data/performance.csv">性能汇总</a>','<a href="chart.html">互动性能图</a><a href="data/performance.csv">性能汇总</a>')
change('gallery.html','<div class="c toolbar" id="subsets">','<div class="c toolbar" id="subsets">')
change('show.html','var(--muted-foreground,#53696f)','color-mix(in srgb, var(--foreground,#192731) 78%, transparent)')
change('compare-summary.py','round(float(t[kk]),3)','round(float(t[kk]),8)')
change('analyze-final.sh','"$PY" inputs.py','''"$PY" inputs.py
"$PY" paired.py
"$PY" exact.py --final
"$PY" draft.py --final
"$PY" compare-summary.py --final
"$RTB/node/bin/node" report.cjs''')
with Path("analyze-final.sh").open('a') as f:
 f.write('''"$PY" final-check.py
"$RTB/node/bin/node" validate-bundle.cjs
"$RTB/node/bin/node" check-more.cjs
"$RTB/node/bin/node" shadow-test.cjs
df -h /Volumes/SkyArcStorage
''')
