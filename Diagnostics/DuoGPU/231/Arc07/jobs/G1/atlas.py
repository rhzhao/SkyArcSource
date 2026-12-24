"""Original 1:1 paired crops and component locations for every nonzero region."""
from PIL import Image,ImageDraw
from collections import defaultdict
from prelim import rows,HERE
from compare import read_pair
from locate import bounds,write_csv
import csv
def grouped(file):
    results=defaultdict(list)
    with (HERE/file).open() as fp:
        for r in csv.DictReader(fp):
            results[r['id']].append(r)
    return results
def main():
    points=grouped('points.csv')
    components=grouped('components.csv')
    dest=HERE/'atlas'
    dest.mkdir(exist_ok=True)
    catalog=[]
    for row in rows():
        tag=row['id']
        if tag not in components:
            continue
        left,right=read_pair(row)
        all_pts=defaultdict(list)
        for p in points[tag]:
            all_pts[p['component']].append((int(p['x']),int(p['y']),int(p['max_abs'])))
        cc=components[tag]
        cols,capacity=7,112
        for start in range(0,len(cc),capacity):
            sub=cc[start:start+capacity]
            rel=f"atlas/{tag}-LR-cc-{start+1:03d}-{start+len(sub):03d}.png"
            sheet=Image.new('RGB',(min(len(sub),cols)*184,23+((len(sub)+cols-1)//cols)*63),'#16191c')
            draw=ImageDraw.Draw(sheet)
            draw.text((5,4),f"{tag}   L  R  mask    1:1    cc   x/y   n   peak",fill='white')
            for i,c in enumerate(sub):
                k=c['component']
                x=int(c['peak_x'])
                y=int(c['peak_y'])
                a,b,z,w=bounds(left,x,y,55,45)
                posx,posy=i%cols*184,23+i//cols*63
                draw.text((posx+2,posy),f"{k}   {x}/{y}    {c['n']}    {c['max_abs']}",fill='#ffb96b' if c['includes_primary']=='1' else '#d0dfe3')
                for off,src in [(2,left),(59,right)]:
                    sheet.paste(src.crop((a,b,z,w)).convert('RGB'),(posx+off,posy+15))
                mask=Image.new('RGB',(55,45),'black')
                for xx,yy,n in all_pts[k]:
                    assert a<=xx<z and b<=yy<w
                    mask.putpixel((xx-a,yy-b),(255,192,43) if n>2 else (30,220,255))
                sheet.paste(mask,(posx+116,posy+15))
                catalog.append(dict(id=tag,component=k,image=rel,row=i//cols+1,column=i%cols+1,x0=a,y0=b,x1=z-1,y1=w-1))
            sheet.save(HERE/rel)
            print(rel)
    assert len(catalog)==sum(map(len,components.values()))
    write_csv('atlas.csv',catalog)
if __name__=='__main__':
    main()
