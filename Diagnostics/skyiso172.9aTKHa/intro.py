import os,csv
from pathlib import Path
t=Path(os.environ['t'])
p=Path('reports/isolation172')
table={(q['tag'],q['period']):q for q in csv.DictReader((p/'city172.csv').open())}
out=(t/'lead').read_text()
for i,name in enumerate(['白天','黄昏','落日','夜间','合计']):
    sel='all' if i==4 else str(i)
    a,b,c=[table[x,sel]for x in ('long-all','long-matched','short-matched')]
    out+='|%s|%.2f|%.1f|%s|%.2f|%.2f|\n'%(name,float(a['fps']),float(a['p95_ms']),a['worst_1s'],float(b['fps']),float(c['fps']))
out+="""
长测来自[前一轮的两次 56 航段飞行](../duo170/README.md)。本次重新按每段内的实际间隔合并，城市共 388.87 秒。短测 47.83 秒。末两列使用相同住宅及高楼航段。41 号落日远景另作约 5 秒短飞，26.19 FPS、P95 45.84 毫秒、最慢一秒 22 帧。[短飞原始记录](raw/172-A2/flight.csv)　·　[41 号原始记录](raw/172-A3/flight.csv)　·　[城市汇总](city172.csv)　·　[逐轮数据](flight172.csv)
"""
(t/'intro').write_text(out)
