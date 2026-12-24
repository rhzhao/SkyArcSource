"""Draw the measured runs only. No conversion from GPU execution time to FPS."""
from run import D
from pathlib import Path
import csv,math,re
R=Path('/Volumes/SkyArcStorage/Deliveries/Materials211')
src=D/'metrics/travel.csv'
with src.open() as f: data=list(csv.DictReader(f))
with (D/'metrics/city_travel.csv').open() as f: city=list(csv.DictReader(f))
assert len(data)==9 and len(city)==3 and all(r['runs_per_arm']=='4' for r in data+city)
names=re.findall(r'leg\("([^"]+)"', (D/'frozen/graphics/src/apple/route.rs').read_text())
out=['''<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>两组离屏飞行</title>
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.4 var(--font-sans,system-ui);color:var(--foreground,#182330);font-variant-numeric:tabular-nums}
header,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{margin:3px 0 13px}header strong{margin-right:auto;font-size:15px}
small,footer,.axis{font-size:12px;opacity:.8}header i{display:inline-block;width:12px;height:8px;border-radius:2px;margin-right:6px}
.a{background:var(--chart-2,#677999);opacity:.65}.b{background:var(--chart-1,#137467)}
.row,.axis{display:grid;grid-template-columns:146px 1fr 130px 64px;gap:10px;align-items:center}
.row{min-height:42px}.row:nth-of-type(4){border-top:1px solid var(--border,#ddd);margin-top:5px;padding-top:5px}
.axis{border-bottom:1px solid var(--border,#ddd);padding-bottom:5px}.row>span:nth-child(n+3),.axis>span:nth-child(n+3){text-align:right}
.axis div{display:flex;justify-content:space-between}
.plot{display:grid;align-content:center;height:39px;gap:3px;background:linear-gradient(to right,var(--border,#e5ebed) 1px,transparent 1px) left/25% 100%;border-right:1px solid var(--border,#ddd)}
.plot i{display:block;height:9px;border-radius:0 2px 2px 0}
footer{border-top:1px solid var(--border,#ccc);padding-top:8px;margin-top:6px;gap:4px}
@media(max-width:580px){body{font-size:12px}.row,.axis{grid-template-columns:91px 1fr 69px 50px;gap:4px}.axis{font-size:10px}.row{min-height:49px}.num{display:grid}.arrow{display:none}.axis div span:nth-child(even){display:none}header{gap:8px}header strong{width:100%;font-size:14px}}
</style>
<header><strong>每帧 GPU 耗时 · 毫秒</strong><span><i class="a"></i>210 基线</span><span><i class="b"></i>地形与倒影优化</span></header>
<div class="axis"><span>航段</span><div><span>0</span><span>10</span><span>20</span><span>30</span><span>40</span></div><span>基线 → 组合</span><span>降幅</span></div>''']
for r in sorted(data[1:]+city[1:],key=lambda x:x['id']):
    i=int(r['id'])
    label=r['id']+' '+names[(i-1)%14]
    a,b=map(float,(r['mean_A'],r['mean_B']))
    assert 0<min(a,b)<=max(a,b)<40
    out.append(f'<section class="row"><span>{label}</span><div class="plot" aria-hidden="true"><i class="a" style="width:{2.5*a}%"></i><i class="b" style="width:{2.5*b}%"></i></div><span class="num"><span>{a:.2f}</span><span class="arrow"> → </span><span>{b:.2f}</span></span><span><b>{float(r["pct"]):.1f}%</b></span></section>')
out.append('<footer>09–11 白天，其余为黄昏。20、21 单独成组复飞。M5 Pro · 原生 2853 × 2007 · 硬件光追。每组取四趟平均帧耗的中位数，预滚另计。离屏测量不含显示等待。</footer></html>')
(R/'Results.html').write_text('\n'.join(out))
