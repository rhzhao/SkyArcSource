"""A short chart for the in-thread briefing, using the same summary as the local report."""
import json,os,sys
from pathlib import Path
from html import escape
P=Path(os.environ['P'])
OUT=Path(os.environ['OUT'])
def draw(d,loc):
    sections=[]
    for b in [t for item in d['installs'] for t in ([r for r in d['blocks'] if r['build']==item['build']] or [item])]:
        if 'metrics' not in b:
            k=b['build']-224
            sections.append(f'<section><div class="head"><strong>R{k}　<span>未入组 · {b["build"]}</span></strong><span>不计 FPS</span></div><div class="msg">'+escape(d['unmatched'][str(k)]['brief'])+'</div></section>')
            continue
        a,c=b['ref'],b['new']
        if a==c:a,c='F 首尾','F 中间'
        mode='同码' if b['ref']==b['new'] else ('校准' if b['ref']=='A' else '新稿')
        m=b['metrics']['1000.fps'];t=b['metrics']['zones.town_gpu']
        if not b['matched_streaming']:mode+=' · 上传不同'
        names=[a,c]
        body=''
        for left in [True,False]:
            ref='ref'if left else'new'
            z=m[ref];u=t[ref]
            val=min(100,z/60*100)
            body+=f'<div class="trial"><span class="arm">{escape(names[0 if left else 1])}</span><span class="band"><span class="bar r{int(left)}" style="width:{val:.4f}%"></span></span><b>{z:.2f}</b><span>{u:.2f}</span></div>'
        focus=('绝对差 '+f"{m['abs_delta']:.3f} FPS") if a.startswith('F 首尾') else 'Δ '+f"{m['delta']:+.3f} FPS"
        sections.append(f'''<section><div class="head"><strong>R{b['stage']}　<span>{escape(mode)} · {b['build']}</span></strong><span>{focus}</span></div>{body}</section>''')
    content="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;font:14px/1.4 var(--font-sans);font-variant-numeric:tabular-nums;color:var(--foreground)}
.trial,.labels{display:grid;grid-template-columns:56px 1fr 76px 95px;align-items:center;gap:8px;text-align:right}.band,.bar{display:block;height:11px;border-radius:3px}
.band{background:var(--secondary)}.r0{background:var(--chart-2)}.r1{background:var(--chart-1)}
.msg{font-size:13px;color:var(--muted-foreground);padding-top:3px}.labels{font-size:12px;color:var(--muted-foreground);padding:3px 0 8px}
.label{text-align:left;grid-column:span 2}section{border-top:1px solid var(--border);padding:9px 0 8px}.trial{height:24px}.arm{text-align:left;font-weight:600}
.head{display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:5px}.head strong span{font-size:13px;font-weight:450;color:var(--muted-foreground)}.head>span{font-family:var(--font-mono);font-size:13px;font-weight:600}
.foot{font-size:12px;color:var(--muted-foreground);line-height:1.55;border-top:1px solid var(--border);padding-top:6px}
@media(max-width:430px){.labels,.trial{grid-template-columns:48px 1fr 53px 83px;gap:5px}.labels,.foot{font-size:11px}body{font-size:13px}.head>span,.head strong span{font-size:12px}}
</style></head><body><div class="labels"><span class="label">白天实飞 · 去首秒</span><span>FPS ↑</span><span>老城 GPU ms ↓</span></div>""" + ''.join(sections) + """<div class="foot">每行取两趟均值，条长表示上屏 FPS，满格为 60。Δ 为本组下行减上行。老城上传次数不同的组仅供观察。</div></body></html>"""
    loc.write_text(content)
if __name__=='__main__':
    mode=sys.argv[1]
    path=OUT if mode=='final' else P/'tmp'/('preview-'+mode)
    draw(json.loads((path/'data.json').read_text()),P/'tmp/summary.html')
