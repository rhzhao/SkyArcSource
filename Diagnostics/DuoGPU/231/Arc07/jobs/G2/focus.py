"""G2: independent manually selected screen rectangles, [x0,x1) x [y0,y1). Each rectangle stays in its own image."""
import csv,itertools
from PIL import Image,ImageDraw,ImageChops
from initial import HOME,original,dims
from integrity import entries
OUT=HOME/'evidence'
# Only screen-space observations. Do not use these as material or scene masks.
RECTS=[
(1,'water',(806,399,1006,468)),
(3,'canopy edge',(760,442,865,502)),
(3,'shore',(1220,499,1410,576)),
(3,'water',(1000,652,1268,812)),
(5,'water',(622,379,674,422)),
(6,'water',(819,397,972,459)),
(8,'water',(1920,1196,2190,1356)),
(11,'water',(690,330,808,430)),
(13,'water',(1620,700,1790,843)),
(13,'lower facade A',(1704,1672,1848,1786)),
(13,'lower facade B',(609,1712,753,1826)),
(17,'wing edge',(310,530,444,635)),
(17,'shadow',(996,875,1195,948)),
(17,'water',(1080,1014,1320,1074)),
(19,'shore A',(940,268,1064,373)),
(19,'shore B',(1066,326,1214,391)),
(19,'water',(684,333,799,423)),
(20,'water',(1150,930,1395,1024)),
(22,'shadow',(316,846,485,948)),
(22,'water',(332,998,534,1062)),
(23,'water',(1240,676,1500,796)),
(26,'shore A',(0,443,145,543)),
(26,'shore B',(928,298,1061,404)),
(26,'water',(807,392,950,447)),
(27,'facade large CC',(277,894,490,1042)),
(27,'water',(1890,1850,2160,1990)),
(28,'water',(1230,720,1430,870)),
(95,'water',(1230,720,1430,870)),
(129,'water',(1150,930,1395,1024))]
def page(slices,out):
    tags=list(dict.fromkeys(rec[0] for rec in slices))
    name='_'.join(tags)+'-LR-focus.png'
    img=Image.new('RGB',(982,len(slices)*202),(20,20,24))
    d=ImageDraw.Draw(img)
    for line,rec in enumerate(slices):
        tag,nm,b,patches,n,m=rec
        y=line*202
        d.text((7,y+3),f"{tag} L  {nm}    ({b[0]},{b[1]})",fill='#fff')
        d.text((335,y+3),f"{tag} R    ({b[2]-b[0]}x{b[3]-b[1]})",fill='#fff')
        d.text((662,y+3),f"{tag}   L/R mask   n={n}   max={m}",fill='#fff')
        for k,patch in enumerate(patches):
            scale=min(3,320//patch.width,175//patch.height)
            siz=(patch.width*scale,patch.height*scale)
            img.paste(patch.resize(siz,Image.Resampling.NEAREST),(k*328+4,y+22))
        out.writerow((tag,nm,*b,n,m,scale,'evidence/'+name,line+1))
    img.save(OUT/name,compress_level=1)
def run():
    rows=entries()
    with (HOME/'points.csv').open(newline='') as f:
        allpoints=[(t['id'],int(t['x']),int(t['y']),int(t['absmax'])) for t in csv.DictReader(f)]
    items=[]
    for k,group in itertools.groupby(RECTS,key=lambda t:t[0]):
        row=rows[k-1]
        tag=row['id']
        pair=[original(row,s) for s in 'LR']
        w,h=dims(row)
        for _,nm,b in group:
            x0,y0,x1,y1=b
            assert 0<=x0<x1<=w and 0<=y0<y1<=h
            crops=[p.crop(b) for p in pair]
            channels=ImageChops.difference(*crops).split()
            union=channels[0]
            for channel in channels[1:]:
                union=ImageChops.lighter(union,channel)
            n=(x1-x0)*(y1-y0)-union.histogram()[0]
            m=union.getextrema()[1]
            vals=[a for t,x,y,a in allpoints if t==tag and x0<=x<x1 and y0<=y<y1]
            assert n==len(vals) and m==max(vals,default=0)
            binary=union.point(lambda v:255 if v else 0)
            items.append((tag,nm,b,[p.convert('RGB') for p in crops]+[binary],n,m))
    with (HOME/'focus.csv').open('w',newline='') as f:
        out=csv.writer(f)
        out.writerow('id screen_sample x0 y0 x1_excl y1_excl changed max_abs scale locator row'.split())
        for idx in range(0,len(items),6):
            page(items[idx:idx+6],out)
if __name__=='__main__': run()
