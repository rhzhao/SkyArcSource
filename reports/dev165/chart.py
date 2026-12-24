"""Rebuild the local chart from the verified timing summary."""
from pathlib import Path
import csv,json
dest=Path(__file__).resolve().parent
src=(dest.parent/'apple164'/'bench.html').read_text()
rows=list(csv.DictReader((dest/'timing.csv').open()))
data={}
for mode,ids in [('fixed','03 15 20 25 33 34 49'),('motion','03 33 34')]:
    samples=[r for r in rows if r["mode"]==mode]
    assert [(r['view'],r['version']) for r in samples]==[(i,v) for i in ids.split() for v in ['before','after']]
    data[mode]=[[float(r[k]) for k in ('ms_p50','ms_p95')] for r in samples]
src=src[:src.index('const data=')]+'const data='+json.dumps(data)+';\n'+src[src.index('const names='):]
src=src.replace("SkyArc A1 · 163 与 164 帧耗时","SkyArc Dev 165 · 离屏帧耗时").replace('SkyArc A1 · GPU 渲染对照','SkyArc Dev · 单帧耗时').replace('Build 163','优化前').replace('Build 164','Dev 165')
src=src.replace("'34':['驾驶舱','白天']","'34':['驾驶舱','白天'],'49':['东岸仰视','白天 · 无海面']").replace("mode='motion',stat=1","mode='fixed',stat=0").replace("'25','33','34'];","'25','33','34','49'];")
src=src.replace("(moving?'相邻帧 GPU 完成间隔':'编码至 GPU 完成')+' · 毫秒，越短越好'", "'从编码到 GPU 完成 · 毫秒，越短越好'")
src=src[:src.index(" pick('footer')")]+""" pick('footer').textContent='M5 Pro · wgpu / Metal · 软件光追 · 1024 × 640。每版每机位 '+(moving?'180 帧，东岸以完整画质转向。':'120 帧。')+(stat?'P95 表示 95% 的样本耗时不超过该值。':'')+'逐帧等待 GPU，未计界面、超分与上屏。';
"""+src[src.index("}\ndocument.querySelectorAll('button').forEach(b=>b.onclick"):]
(dest/'bench.html').write_text(src)
