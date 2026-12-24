"""Blind per-id spatial and strictly adjacent context. No cross-number alignment."""
from initial import HOME, original, dims
from integrity import entries
from PIL import Image,ImageDraw
import csv
from collections import defaultdict
OUT=HOME/'evidence'
def inspect():
    rows=entries()
    with (HOME/'pixels.csv').open(newline='') as f:
        refs=list(csv.DictReader(f))
    points=defaultdict(list)
    with (HOME/'points.csv').open(newline='') as f:
        for r in csv.DictReader(f):
            points[r['id']].append((int(r['x']),int(r['y']),int(r['absmax'])))
    for row in rows:
        tag=row['id']
        pts=points[tag]
        if not pts: continue
        w,h=dims(row)
        img=original(row,'L').convert('RGB')
        draw=ImageDraw.Draw(img)
        scale=1 if w==1536 else 2
        for x,y,d in sorted(pts,key=lambda q:q[-1]):
            ink='#f72aad' if d>=3 else '#ffe440'
            radius=3*scale
            draw.ellipse((x-radius,y-radius,x+radius,y+radius),outline=ink,width=scale)
        draw.rectangle((0,0,464*scale,21*scale),fill='black')
        draw.text((6,3),f'{tag} L     all differing coordinates   yellow = 1..2   pink = 3+   n={len(pts)}',fill='white')
        if scale==2:
            img=img.resize((1427,1004),Image.Resampling.LANCZOS)
        img.save(OUT / (tag+'-L-map.png'),compress_level=1)
    for row in rows:
        if row['group']=='K' or not points[row['id']]:
            continue
        tag=row['id']
        i=int(tag)-1
        x,y=int(refs[i]['x']),int(refs[i]['y'])
        x0=min(max(0,x-160),1536-320)
        y0=min(max(0,y-112),1081-224)
        page=Image.new('RGB',(977,3*254),(20,20,20))
        d=ImageDraw.Draw(page)
        labels=[]
        for line,j in enumerate([i-1,i,i+1]):
            record=rows[j]
            assert record['group']==row['group'] and int(record['seq'])-int(row['seq'])==j-i
            cur=record['id']
            labels.append(cur)
            for k,s in enumerate('LR'):
                crop=original(record,s).convert('RGB').crop((x0,y0,x0+320,y0+224))
                d.text((328*k+4,254*line+5),f"{cur} {s}    {row['group']} {record['seq']}     1:1    ({x0},{y0})",fill='white')
                page.paste(crop,(328*k,254*line+24))
            d.text((660,254*line+5),f"{cur}   diff n={len(points[cur])}  same screen region",fill='white')
            mk=Image.new('RGB',(320,224),'black')
            for a,b,_ in points[cur]:
                mk.putpixel((a-x0,b-y0),(255,255,255))
            page.paste(mk,(656,254*line+24))
        page.save(OUT/('_'.join(labels)+'-LR-adjacent.png'),compress_level=1)
if __name__=='__main__': inspect()
