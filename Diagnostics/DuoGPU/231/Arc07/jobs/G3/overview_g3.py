"""Blind sequence overview in index order, with native 1:1 and 8x neighboring crops."""
import csv
from PIL import Image,ImageDraw
from g3view import HERE,SIDES,index,decode,read,digest
from inspect_g3 import bbox4
def get(row,s):
    raw=read(row,s)
    if digest(raw)!=row[s+'_sha']: raise ValueError('source mismatch')
    return decode(row,raw)
def series(rows):
    directory=HERE/'overview'
    directory.mkdir(exist_ok=True)
    for start in range(0,len(rows),15):
        page=rows[start:start+15]
        if len({r['group'] for r in page})!=1: raise ValueError('group mixed')
        sheet=Image.new('RGB',(3*454,5*181),(23,26,31)); d=ImageDraw.Draw(sheet)
        for j,row in enumerate(page):
            u=j%3*454; v=j//3*181
            for i,s in enumerate(SIDES):
                src=get(row,s)
                x=u+i*222
                d.text((x+3,v+2),f"{row['id']}   {s}   /   {row['group']}   {row['seq']}",fill='white')
                sheet.paste(src.convert('RGB').resize((220,155),Image.Resampling.LANCZOS,reducing_gap=2),(x,v+18))
        sheet.save(directory/(page[0]['id']+'-'+page[-1]['id']+'-LR.png'),compress_level=1)
def neighbor(rows):
    directory=HERE/'neighbors'
    directory.mkdir(exist_ok=True)
    with (HERE/'pairs.csv').open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            if r['group']=='K' or int(r['diff_px'])==0: continue
            k=int(r['id'])-1; x=int(r['x']); y=int(r['y'])
            page=[p for p in rows[max(0,k-1):k+2] if p['group']==r['group']]
            sheet=Image.new('RGB',(1392,310*len(page)),(21,25,28)); d=ImageDraw.Draw(sheet)
            for j,row in enumerate(page):
                l,t,b,h=bbox4(1536,1081,x,y,396,270)
                lm,tm,bm,hm=bbox4(1536,1081,x,y,35,33)
                for i,s in enumerate(SIDES):
                    src=get(row,s)
                    u=402*i; v=j*310
                    d.text((u+2,v+4),f"{row['id']}  {s}   1:1   from ({l},{t})   pixel ({x},{y})",fill='white')
                    sheet.paste(src.crop((l,t,b,h)).convert('RGB'),(u,v+25))
                    u=820+i*286
                    d.text((u,v+4),f"{row['id']}  {s}   8x   {src.getpixel((x,y))}",fill='white')
                    sheet.paste(src.crop((lm,tm,bm,hm)).resize((280,264),Image.Resampling.NEAREST).convert('RGB'),(u,v+25))
                    cx=u+(x-lm)*8; cy=v+25+(y-tm)*8
                    d.rectangle((cx-1,cy-1,cx+8,cy+8),outline='#ff9b00',width=1)
            sheet.save(directory/('_'.join(p['id'] for p in page)+'-LR.png'),compress_level=1)
if __name__=='__main__':
    rows=index(); series(rows); neighbor(rows)
