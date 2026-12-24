from pathlib import Path
from make import *
import make
r=scratch/'proof'
r.mkdir(exist_ok=True)
make.root=r
proof=scratch/'proof.jpg'
Image.new('RGB',(400,400),'#315568').save(proof)
make.getimages=lambda _: [proof]*28
years=[]
for i in range(1,15):
    years.append(f"## {i:02} {stops[i-1]+1}–{stops[i]}年 港口与城市\n### 全境\n"+'高纬度，低雪线，基于地形重建文明发展史。'*16+'\n### 河口城区\n早期聚落与桥梁。')
(r/'history.md').write_text('\n'.join(years))
book(parse())
