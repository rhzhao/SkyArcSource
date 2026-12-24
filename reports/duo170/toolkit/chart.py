#!/usr/bin/env python3
"""Generate a self-contained inline chart from the measured presentation intervals."""
import csv
from pathlib import Path
R=Path(__file__).resolve().parents[1]
with (R/'summary.csv').open() as f:
    stats={(v['run'],v['group'],v['period']):v for v in csv.DictReader(f)}
runs=('169a','169b','full172','full172b')
def row(tag, name, key, cap, period='合计'):
    a,b=[stats[t,key,period] for t in tag]
    def mark(stat):
        length=100*float(stat['fps'])/cap
        return f'<div class="track"><i style="width:{length:.3f}%"></i></div><b>{float(stat["fps"]):.1f}</b><span>{int(float(stat["worst_1s"]))}</span><span>{float(stat["p95"]):.1f}</span>'
    return '<div class="pair"><strong>'+name+'</strong><div class="r">'+mark(a)+'</div><div class="r second">'+mark(b)+'</div></div>'
head='<div class="labels"><span></span><span>平均 FPS</span><span>最低 1 秒</span><span>P95 毫秒</span></div>'
city=''.join(row(runs[2:],p,'城市八段',45,p) for p in ('白天','黄昏','落日','夜间'))
pulse=''.join(row(tags,label,'M 0.95–1.05',25) for tags,label in ((runs[:2],'169'),(runs[2:],'172')))
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<style>
*{box-sizing:border-box}body{margin:0;font:13px/1.45 var(--font-sans,system-ui);font-variant-numeric:tabular-nums;color:var(--foreground,#233446)}
main{--name:48px;--val:42px;--min:72px;--p:78px}
section{margin:0 0 19px}header,.legend{display:flex;align-items:baseline;gap:14px;justify-content:space-between;flex-wrap:wrap}
.legend{gap:12px;font-size:12px;justify-content:flex-start}
u{display:inline-block;width:10px;height:10px;margin-right:5px;border-radius:2px}
h2{font-size:15px;margin:2px 0;font-weight:600}
.labels,.r{display:grid;text-align:right;align-items:center;grid-template-columns:1fr var(--val) var(--min) var(--p)}
.labels{grid-template-columns:var(--name) 1fr var(--min) var(--p);font-size:12px;margin:9px 0 3px;color:color-mix(in srgb,var(--foreground,#233446) 75%,var(--background,#fff))}
.pair{border-top:1px solid var(--border,#dae0e3);display:grid;grid-template-columns:var(--name) 1fr;padding:5px 0;row-gap:2px}
strong{grid-row:span 2;align-self:center;font-weight:550}
.track{height:9px;background:var(--muted,#ebf0f6);border-radius:2px;overflow:hidden}
i{display:block;height:9px;border-radius:2px}i,u{background:var(--chart-1,#137c9d)}.second i,u.alt{background:var(--chart-2,#a55a1a)}
b{font-weight:600}small{display:block;color:color-mix(in srgb,var(--foreground,#233446) 75%,var(--background,#fff));font-size:12px;margin-top:4px}
@media(max-width:480px){main{--name:38px;--val:36px;--min:62px;--p:64px}header{gap:4px}.labels{font-size:11px}}
</style><main><section><header><h2>城市八段　Build 172</h2><div class="legend"><span><u></u>第一轮</span><span><u class="alt"></u>第二轮</span></div></header>"""+head+city+"""
<small>每条满格为目标均值 45 FPS，最低一秒的目标为 30 帧。</small></section>
<section><header><h2>跨音速　M 0.95–1.05</h2><div class="legend"><span><u></u>第一轮</span><span><u class="alt"></u>第二轮</span></div></header>"""+head+pulse+"""
<small>四时段合计，每条满格为 25 FPS。169 取上轮两次长测。P95 为上屏间隔的第 95 百分位，越短越好。</small></section></main></html>"""
(R/'chart.html').write_text(html)
