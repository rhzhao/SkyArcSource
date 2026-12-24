from pathlib import Path
import csv,os
D=Path(os.environ['D']);R=Path('/Volumes/SkyArcStorage/Deliveries/0.10.24')
data=list(csv.DictReader((D/'phone206/stages-diff.csv').open()))
names={r['id']:r['scene'] for r in csv.DictReader(next((D/'base').glob('timing-*/data/results.csv')).open())}
html="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{box-sizing:border-box}body{margin:0;font-family:var(--font-sans,system-ui);font-size:13px;font-variant-numeric:tabular-nums}
.legend,.lines{display:flex;align-items:center;gap:9px;flex-wrap:wrap}.legend{font-size:12px;margin:4px 0 10px}.unit{margin-right:auto}
.marker{border-radius:2px;height:9px;width:9px;display:inline-block;margin-right:4px}
.a{background:var(--chart-4,#99774f)}.b{background:var(--chart-2,#178d82)}
section{display:grid;grid-template-columns:120px 1fr 63px;gap:8px;align-items:center;min-height:52px;border-top:1px solid var(--border,#8884)}
.bars{display:grid;grid-template-columns:1fr 42px;align-items:center;height:42px;column-gap:4px;font:12px var(--font-mono,monospace);text-align:right}
.bars div{height:10px;border-radius:0 3px 3px 0}
small{font-size:11px;color:var(--muted-foreground,#777)}
strong{text-align:right;font-size:14px}footer{font-size:12px;color:var(--muted-foreground,#777);margin:5px 0}
@media(max-width:460px){section{grid-template-columns:78px 1fr 49px;gap:6px}section label small{display:block}section label{font-size:12px}.unit{width:100%}strong{font-size:12px}}
</style></head><body>
<div class="legend"><span class="unit">主画面片元耗时 · 毫秒，越短越好</span><span><i class="marker a"></i>原管线</span><span><i class="marker b"></i>黄昏优化</span></div>"""
for id in ['16','17','19','20','21','27']:
 [q]=[r for r in data if r['stage']=='Survey and flight' and r['phase']=='f' and r['id']==id]
 a,b=float(q['base']),float(q['alt'])
 html+=f'<section><label><small>{id}</small> {names[id]}</label><div class="bars"><div class="a" style="width:{100*a/45:.2f}%"></div>{a:.2f}<div class="b" style="width:{100*b/45:.2f}%"></div>{b:.2f}</div><strong>−{100*(a-b)/a:.1f}%</strong></section>'
html+="<footer>iPhone Duo · 均衡档 · 晴朗黄昏 · 硬件光追。Build 206 同包交替测试，每个机位每种设置各 16 帧。这里仅计固定机位的一个 GPU 阶段。</footer></body></html>"
(R/'Dusk.html').write_text(html)
