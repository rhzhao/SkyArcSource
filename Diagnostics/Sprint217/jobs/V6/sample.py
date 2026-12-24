from PIL import Image, ImageDraw, ImageChops, ImageStat
from pathlib import Path
import os,time,csv
import numpy as np
from collections import defaultdict
gdir={g:Path(os.environ[g]) for g in ['C','X']}
def fn(g,arm,i,ms):return gdir[g]/arm/f'{i}-{ms:05d}-0.png'
def read(p):
 with Image.open(p) as im: a=im.convert('RGB')
 time.sleep(.055)
 return a
def diff(a,b):
 d=ImageChops.difference(a,b)
 r,g,b=d.split()
 s=ImageChops.lighter(r,ImageChops.lighter(g,b))
 h=s.histogram()
 return (sum(h[1:]),sum(h[9:]),sum(h[33:]),s.getextrema()[1])
def rows(g):
 with (gdir[g]/'diff.csv').open() as stream: return list(csv.DictReader(stream))
def mask(a,b):
 d=ImageChops.difference(a,b)
 rect=d.getbbox()
 if not rect:return set()
 z=np.asarray(d.crop(rect))
 y,x=(z.max(axis=2)>8).nonzero()
 return set(zip(x+rect[0],y+rect[1]))
with open('coordinates.csv','w') as out:
 wr=csv.writer(out)
 wr.writerow(['id','ms','group','same_union_gt8','cross_union_gt8','same_cross_symmetric_difference','AB_AB2_overlap','AB','AB2','AA','BB'])
 for i in [14,28]:
  for g in ['C','X']:
   records=[r for r in rows(g) if r['id']==str(i)]
   for ms in sorted(set(int(r['ms']) for r in records if int(r['gt8']))):
    rec={r['pair']:r for r in records if int(r['ms'])==ms}
    a=read(fn(g,'A',i,ms)); b=read(fn(g,'B',i,ms))
    a2=read(fn(g,'repeatAA',i,ms)) if int(rec['AA']['n']) else a
    b2=read(fn(g,'repeatBB',i,ms)) if int(rec['BB']['n']) else b
    m={k:mask(*arms) for k,arms in [('AB',(a,b)),('AB2',(a2,b2)),('AA',(a,a2)),('BB',(b,b2))]}
    for k in m:assert len(m[k])==int(rec[k]['gt8'])
    same=m['AA']|m['BB']; cross=m['AB']|m['AB2']
    r=[i,ms,g,len(same),len(cross),len(same^cross),len(m['AB']&m['AB2']),*[len(m[k]) for k in ('AB','AB2','AA','BB')]]
    wr.writerow(r);print(*r)
    del a,b,a2,b2
with open('cloud.csv','w') as out:
 wr=csv.writer(out)
 boxes=[(1380,853,1450,905),(1840,918,2060,986),(1150,655,1620,789),(300,40,690,109)]
 wr.writerow(['id','ms','group_arm','luma_canopy','luma_over_lake','luma_over_skyline','luma_sky','vs_XB_key_rgb_nonzero_gt8_gt32_peak'])
 for i in [14,28]:
  tile=Image.new('RGB',(3*390+4,366))
  for ms in [7867,8000,8033,8067,8083,8100,8133,8233,8333,8467,8600,8733,8900]:
   base=read(fn('X','B',i,ms))
   key=ms in [8067,8083,8100]
   if key:
    offset=[8067,8083,8100].index(ms)*392
    for k,rect in enumerate([(1260,730,1650,898),(1810,842,2200,1010)]):
     tile.paste(base.crop(rect),(offset,24+k*170))
    ImageDraw.Draw(tile).text((offset+2,5),f"{i} X/B {ms} ms")
   for g,arm in ([('C','A'),('C','B'),('X','A'),('X','B')] if key else [('X','B')]):
    im=base if (g,arm)==('X','B') else read(fn(g,arm,i,ms))
    vals=[round(ImageStat.Stat(im.crop(box).convert('L')).mean[0],4) for box in boxes]
    stats=diff(im,base) if key and im is not base else ''
    wr.writerow([i,ms,g+arm,*vals,stats])
   if ms==8083:base.crop((310,0,1180,170)).save(f'{i}-X-08083-sky.png',compress_level=1)
  tile.save(f'{i}-X-08067-08083-08100-details.png',compress_level=1)
