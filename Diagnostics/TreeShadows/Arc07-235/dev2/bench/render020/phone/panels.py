"""Create a self-contained, fluid display of one complete 56-leg release run."""
from pathlib import Path
import argparse
import csv
import html
import math


def get(folder,name):
    with (folder/(name+'.csv')).open(newline='') as f:
        return [r for r in csv.DictReader(f) if r['window']=='measured']


def panels(folder,build):
    rows=get(folder,'total')
    legs=get(folder,'legs')
    if [x['id'] for x in legs]!=[f'{i:02}' for i in range(1,57)] or any(x['valid']!='True' for x in legs):
        raise ValueError('All 56 validated legs required')
    city={x['period']:x for x in rows if x['subset']=='city'}
    if len(city)!=5 or city['*']['n']!='32' or not all(city[str(i)]['n']=='8' for i in range(4)):
        raise ValueError('Eight city segments per period required')
    by_id={r['id']:r for r in legs}
    names=('白天','黄昏','暮光','夜间')
    order=('0','1','2','3')
    vals=[(float(city[k]['fps']),int(city[k]['worst_1s'])) for k in order]
    if not all(math.isfinite(v) and 0<=v<=61 for p in vals for v in p):
        raise ValueError(vals)
    ceiling=max(50,math.ceil(max(v for p in vals for v in p)/5)*5)
    def scale(n):
        return f'{100*n/ceiling:.3f}%'
    def picture(k,name,fps,minimum):
        bad=city[k]['id']
        scene=html.escape(by_id[bad]['scene'])
        if int(by_id[bad]['worst_1s'])!=minimum: raise ValueError(bad)
        return f"""<div class="stage"><div><strong>{name}</strong>
             <small>最慢 {bad}</small></div><div class="plots">
             <div class="track"><i style="width:{scale(fps)}"></i><b style="left:{scale(45)}"></b></div>
             <div class="track slow"><i style="width:{scale(minimum)}"></i><b style="left:{scale(30)}"></b></div></div>
             <div class="numbers"><span>{fps:.1f}</span><span>{minimum:d}</span></div>
             <span class="location">{bad}　{scene}</span></div>"""
    core=city['*']
    heat=core['min_heat'] if core['min_heat']==core['max_heat'] else core['min_heat']+'–'+core['max_heat']
    chart=''.join(picture(k,n,*v) for k,n,v in zip(order,names,vals))
    return """<!doctype html><html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>
    :root{color-scheme:light dark}
    body{margin:0;font-family:var(--font-sans,system-ui);font-size:14px;color:var(--foreground,CanvasText);font-variant-numeric:tabular-nums;line-height:1.45}
    main{display:grid;gap:13px}
    .keys,footer{color:var(--muted-foreground,GrayText);font-size:12px}
    .keys{display:flex;gap:5px 16px;flex-wrap:wrap}
    .keys span{display:flex;align-items:center;gap:6px}
    .keys i{width:11px;height:8px;border-radius:2px}
    i{background:var(--chart-1,#278779)}
    .slow i{background:var(--chart-2,#d38b44)}
    .stage{display:grid;grid-template-columns:57px minmax(100px,1fr) 41px minmax(128px,auto);align-items:center;gap:12px}
    strong{font-weight:600}
    .plots,.numbers{display:grid;gap:8px}
    .numbers{font-size:13px;text-align:right;line-height:12px}
    .track{height:12px;position:relative;background:var(--secondary,rgba(105,128,140,.14));border-radius:3px}
    .track i{display:block;height:100%;border-radius:3px}
    .track b{height:16px;position:absolute;top:-2px;border-left:1.5px solid var(--foreground,CanvasText)}
    .location{font-size:12px;padding-left:5px}
    small{display:none}
    footer{padding-top:9px;border-top:1px solid var(--border,rgba(125,125,125,.35))}
    @media(max-width:560px){.stage{grid-template-columns:52px 1fr 36px;gap:6px}.location{display:none}small{display:block;color:var(--muted-foreground,GrayText);font-size:10px}}
    </style><main>
    <div class="keys"><span><i></i>城区平均 FPS　目标 45</span><span class="slow"><i></i>最慢完整一秒帧数　目标 30</span></div>
    """+chart+f"""
    <footer>Build {int(build)} · iPhone Duo · 热级 {heat} · 均衡档硬件光追与 MetalFX<br>同一趟 56 段飞行，每个时段取 8 段城区。竖线表示目标，右侧数字为实测值。最低值只在同一航段的完整一秒内计算。</footer>
    </main></html>"""


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('build',type=int)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    import json
    meta=json.loads((args.directory/'run.json').read_text())
    if meta['build']!=args.build or meta['mode']!='timing':
        raise ValueError('unmatched run')
    args.out.write_text(panels(args.directory,args.build),encoding='utf8')
