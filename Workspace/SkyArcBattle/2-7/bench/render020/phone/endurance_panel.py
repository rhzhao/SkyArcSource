"""Self-contained comparison of two verified, independent Build 192 runs."""
import argparse
import csv
import html
import math
from collections import defaultdict
from pathlib import Path


def panel(folder):
    def rows(file):
        with (folder/file).open() as f:
            return [r for r in csv.DictReader(f) if r['mode']=='timing' and r['build']=='192']
    grouped=defaultdict(dict)
    for r in rows('summary.csv'):
        if r['subset']=='city':
            p=r['period']
            if r['n']!=('32' if p=='*' else '8') or p in grouped[r['run']]:
                raise ValueError(r)
            grouped[r['run']][p]=r
    runs=list(grouped)
    routes=rows('routes.csv')
    for run in runs:
        if [r['id'] for r in routes if r['run']==run] != [f'{i:02}' for i in range(1,57)]:
            raise ValueError(run)
    if len(runs)!=2 or any(set(g)!=set('*0123') for g in grouped.values()):
        raise ValueError('Two complete runs required')
    def value(r,k):
        n=float(r[k])
        if not math.isfinite(n) or not 0<=n<61:
            raise ValueError(n)
        return n
    def cell(row,k):
        score=value(row,k)
        label=f'{score:.1f}' if k=='fps' else str(int(score))
        return f'<div class="cell"><div><i style="width:{min(score,60)*100/60:.2f}%"></i></div><span>{label}</span></div>'
    blocks=[]
    for p,title in zip('*0123',('城区','白天','黄昏','暮光','夜间')):
        items=[]
        for i,run in enumerate(runs):
            row=grouped[run][p]
            slow=next(r for r in routes if r['run']==run and r['id']==row['id'])
            if row['worst_1s']!=slow['worst_1s'] or slow['city']!='1':
                raise ValueError(slow)
            desc=html.escape(slow['id']+' '+slow['scene'])
            items.append(f'<div class="run k{i}"><span>第{"一二"[i]}趟</span>{cell(row,"fps")}{cell(row,"worst_1s")}<small title="{desc}">{desc}</small></div>')
        blocks.append(f'<section><b>{title}</b><div>{"".join(items)}</div></section>')
    thermal=sorted(set(x for bundle in grouped.values() for x in (bundle['*']['min_heat'],bundle['*']['max_heat'])))
    return """<!doctype html><html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc Build 192 · 城区两趟长测</title>
<style>
:root{color-scheme:light dark}
body{margin:0;font-family:var(--font-sans,system-ui);color:var(--foreground,CanvasText);font-size:13px;line-height:1.4;font-variant-numeric:tabular-nums}
main{display:grid;gap:10px}
section,header{display:grid;grid-template-columns:48px 1fr;align-items:center}
.run,.columns{display:grid;grid-template-columns:42px 1fr 1fr 132px;gap:14px;align-items:center}
section{border-top:1px solid var(--border,rgba(140,145,146,.32));padding-top:10px}
.run+.run{margin-top:5px}
b{font-size:14px;font-weight:600}
small,.run>span,footer{font-size:12px;color:var(--muted-foreground,GrayText)}
.cell{display:grid;grid-template-columns:1fr 32px;align-items:center;gap:5px;text-align:right}
.cell:nth-child(3){grid-template-columns:1fr 20px}
.cell div{position:relative;background:var(--secondary,rgba(160,160,165,.14));border-radius:2px}
.cell i{display:block;height:10px;background:var(--chart-1,#219080);border-radius:2px}
.k1 i{background:var(--chart-2,#d78a44)}
.cell div:after{position:absolute;top:-2px;left:75%;width:1.5px;height:14px;content:'';background:var(--foreground,CanvasText)}
.cell:nth-child(3) div:after{left:50%}
footer{padding-top:8px;border-top:1px solid var(--border,rgba(140,145,146,.32))}
@media(max-width:610px){.run,.columns{grid-template-columns:35px 1fr 1fr;gap:9px}.run small,.columns span:last-child{display:none}header,section{grid-template-columns:40px 1fr}}
@media(max-width:390px){.cell{gap:1px}.run,.columns{gap:5px}.columns,.run>span{font-size:11px}b{font-size:13px}.cell:nth-child(3){grid-template-columns:1fr 17px}}
</style><main><header><b>时段</b><div class="columns"><span></span><span>平均 FPS</span><span>最慢一秒帧数</span><span>最慢航段</span></div></header>""" + ''.join(blocks) + f"""
<footer>Build 192 · iPhone Duo · 热级 {'–'.join(thermal)} · 均衡档硬件光追和 MetalFX<br>
每趟飞行 56 段，各时段取 8 段城区。两列均从 0 到 60，竖线分别标出平均 45 FPS 和最慢一秒 30 帧的目标。按实际呈现间隔汇总，切景间隔单列。</footer></main></html>"""


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    a.output.write_text(panel(a.folder))
