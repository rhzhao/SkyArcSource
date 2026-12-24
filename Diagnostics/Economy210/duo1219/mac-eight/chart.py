from pathlib import Path
import os,csv
r=Path(os.environ['R'])
rows=list(csv.DictReader((r/'route.csv').open()))
h="""<!doctype html><html lang="zh"><meta charset="utf-8"><style>
body{margin:0;color:var(--foreground);font:14px/1.42 var(--font-sans);font-variant-numeric:tabular-nums}
.caption{font-size:12px;opacity:.8}.legend{display:flex;gap:15px;flex-wrap:wrap;margin-bottom:10px}
i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px}
.E{background:var(--chart-2)}.R{background:var(--chart-4)}.B{background:var(--chart-1)}
.group{display:grid;grid-template-columns:81px 1fr;align-items:center;gap:8px;border-top:1px solid var(--border);padding:8px 0}
.name{font-size:14px;font-weight:600}.sub{font-size:12px;opacity:.78}
.bar{display:flex;align-items:center;gap:6px;height:19px;font:12px var(--font-mono)}
.bar u{border-radius:0 3px 3px 0;display:inline-block;height:11px}
@media(max-width:450px){.legend{font-size:12px;gap:9px}.group{grid-template-columns:68px 1fr}.bar{font-size:11px}}
</style><div class="legend"><span><i class="E"></i>省电</span><span><i class="R"></i>均衡关光追</span><span><i class="B"></i>均衡开光追</span></div>"""
for i,t in [(28,'白天'),(30,'黄昏'),(29,'白天城区'),(31,'黄昏城区')]:
 row=rows[i]
 h+=f'<div class="group"><div><div class="name">{t}</div><div class="sub">{row["n_legs"]} 段</div></div><div>'
 for key in 'ERB':
  x=float(row[key]);h+=f'<div class="bar"><u class="{key}" style="width:{x/14*100:.2f}%"></u>{x:.2f}</div>'
 h+='</div></div>'
h+='<div class="caption">M5 Pro · 1536 × 1081 · 每帧场景 GPU 平均耗时（毫秒），越低越快。按轨迹时长加权，未计入超分、界面和上屏。</div></html>'
(r/'chart.html').write_text(h)
