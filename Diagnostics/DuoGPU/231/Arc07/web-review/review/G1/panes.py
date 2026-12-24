"""Present original PNGs through CSS. No raster processing on files. Run in review/G1."""
import csv,html
from pathlib import Path
rows=list(csv.DictReader(open('measurements.csv')))
def panel(z,s,box,sx,sy,zoom,kind):
    w,h=int(z['width']),int(z['height'])
    n=z['id']
    image=f'../../../stage/originals/{n}-{s}.png'
    if box:
        x,y=box
        ox=sx//2-x*zoom
        oy=sy//2-y*zoom
        style=f'position:absolute;top:{oy}px;left:{ox}px;width:{w*zoom}px;height:{h*zoom}px;image-rendering:pixelated'
        label=f"{n}-{s} {kind} ({x},{y}) x{zoom}"
    else:
        style=f'height:100%;width:100%;object-fit:contain;'
        label=f"{n}-{s}  {w}x{h}  {z['changed']}  d{z['peak']}"
    return f'<section><b>{label}</b><div style="width:{sx}px;height:{sy}px"><img src="{image}" style="{style}"></div></section>'
def row(z):
    content=[]
    w,h=int(z['width']),int(z['height'])
    if z['peak_xy']:
        x,y=map(int,z['peak_xy'].split())
        a,b,c,d=map(int,z['max8_bbox'].split())
        ox,oy=(a+c)//2,(b+d)//2
        detail=4 if (w>128) else 2
        cluster=1 if c-a>80 else 2
    else:
        x,y=w//2,h//2
        ox,oy=w//3,h//3
        detail=1
        cluster=1
    for s in 'LR':
        content.append(panel(z,s,None,312,220,0,''))
        content.append(panel(z,s,(x,y),220,220,detail,'P' if z['peak_xy'] else 'C'))
        content.append(panel(z,s,(ox,oy),220,220,cluster,'B' if z['peak_xy'] else 'T'))
    return '<article>'+''.join(content)+'</article>'
ranges=[(271,275),(276,280),(281,285),(286,290),(291,294),(295,297),(298,302),(303,307),(308,312),(313,317),(318,322),(323,327),(328,332)]+[(a,min(a+4,403)) for a in range(333,404,5)]
for f,l in ranges:
    title=f'{f}-{l}'
    page='<!doctype html><meta charset=utf-8><title>'+title+'</title><style>*{margin:0;padding:0}body{background:#13151d;color:#fcfcfc;font:14px/22px monospace}article{display:flex;gap:6px;padding:4px;height:242px}section:nth-child(4){margin-left:12px}div{overflow:hidden;position:relative;background:#21252b}b{white-space:nowrap}</style>'
    page+=''.join(row(z) for z in rows if f<=int(z['id'])<=l)
    Path('pages',title+'.html').write_text(page)
