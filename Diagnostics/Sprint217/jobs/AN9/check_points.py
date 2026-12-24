"""Read only the reported coordinates in existing outputs. No image generation or export."""
from pathlib import Path
from PIL import Image
import csv
R=Path(__file__).resolve().parents[2]/'stock/run'
for name,ids in [('Reef217-photo-2-reef0',['14']),('BBXvsXMixM2-photo-2-fp16',['07','21','27'])]:
    d=R/name
    data=list(csv.DictReader((d/'diff.csv').open()))
    for i in ids:
        pair='AA' if i=='14' else 'AB'
        row=next(x for x in data if x['id']==i and x['pair']==pair)
        xy=tuple(int(row[k]) for k in ('x','y'))
        px={}
        for arm in ('A','B','repeatAA','repeatBB'):
            src=d/arm/(i+'.png')
            if not src.exists():continue
            with Image.open(src) as im:
                assert im.size==(2853,2007) and im.mode=='RGBA'
                px[arm]=im.getpixel(xy)
        assert max(abs(u-v) for u,v in zip(px['A'],px['repeatAA' if i=='14' else 'B']))==int(row['peak'])
        print(name,i,row['ms'],xy,px)
