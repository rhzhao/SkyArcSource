from audit import *
from PIL import ImageDraw,ImageFont
import collections
def cc(mask):
 points=set(zip(*(a.tolist() for a in np.nonzero(mask))))
 while points:
  pt=points.pop(); todo=[pt]
  for y,x in todo:
   for dy in [-1,0,1]:
    for dx in [-1,0,1]:
     pt=(y+dy,x+dx)
     if pt in points:
      points.remove(pt);todo.append(pt)
  ys,xs=zip(*todo)
  yield len(todo),min(xs),min(ys),max(xs),max(ys)
def scale(a): return np.max(a,axis=2)
def spread(imgs):return scale(np.maximum.reduce(imgs)-np.minimum.reduce(imgs))
def stats(d):
 vals=[np.count_nonzero(d),d.max()]
 for m in [1,8,16]:
  vals+=list(max(cc(d>=m),default=(0,'','','','')))
 return vals
areas={
1:[('station',850,1640,1550,2007),('oldtown_block',1600,1060,2240,1580),('castle',2270,1060,2660,1410),('river_crossing',2340,846,2690,950),('towers',1130,380,1960,580),('stadium',410,710,765,834)],
2:[('dome',1140,1310,1470,1655),('oldtown_rows',310,1490,1030,1850),('river_crossing',2510,1100,2650,1240),('towers',970,420,1880,661),('open_water',1740,800,1870,887)],
3:[('towers_right',1990,430,2660,1000),('towers_left',230,430,1080,955),('lake_lower',0,1220,2853,2007),('shore_right',2250,1027,2853,1200),('aircraft_center',1320,901,1550,1140)],
4:[('shore',0,1750,2853,2007),('tower_left',490,550,730,987),('tower_right',2430,665,2720,1720),('aircraft_center',1320,900,1530,1165)],
5:[('treeline',356,0,580,150),('below',0,102,2853,2007)]}
def run():
 with (out/'clusters.csv').open('w') as ff,(out/'regions.csv').open('w') as rf,(out/'peak.csv').open('w') as pf,(out/'overlap.csv').open('w') as of:
  c,r,p,o=map(csv.writer,[ff,rf,pf,of])
  c.writerow(['set','file','letters','pixels','peak']+[f'ge{m}_{k}' for m in [1,8,16] for k in ['max8connected','x0','y0','x1','y1']])
  r.writerow('set file region x0 y0 x1_excl y1_excl pixels maxDelta nGE8 peak_x peak_y'.split())
  p.writerow('set file x y RGB_K RGB_L RGB_M RGB_N RGB_O RGB_P'.split())
  o.writerow('file minDelta day dusk both'.split())
  ds={}
  for (g,f),letters in groups.items():
   if not g.startswith('Nora'):continue
   n=int(f[-5]); period=g[5:]
   ar={a:np.asarray(get(g,f,a).convert('RGB')) for a in letters}
   d=spread(list(ar.values()))
   ds[g,f]=d
   y,x=np.unravel_index(d.argmax(),d.shape)
   p.writerow([g,f,x,y]+['/'.join(map(str,v[y,x])) for v in ar.values()])
   c.writerow([g,f,''.join(letters)]+stats(d))
   if n<5:
    sub={a:v for a,v in ar.items() if a!=('K' if period=='Day' else 'L')}
    c.writerow([g,f,''.join(sub)]+stats(spread(list(sub.values()))))
   for tag,x0,y0,x1,y1 in areas[n]:
    roi=d[y0:y1,x0:x1]
    iy,ix=np.unravel_index(roi.argmax(),roi.shape)
    r.writerow([g,f,tag,x0,y0,x1,y1,np.count_nonzero(roi),roi.max(),np.count_nonzero(roi>=8),x0+ix if roi.max() else '',y0+iy if roi.max() else ''])
   if period=='Dusk':
    for delta in [1,8,16]:
     a=ds['Nora/Day',f]>=delta;z=d>=delta
     o.writerow([f,delta,a.sum(),z.sum(),(a&z).sum()])
   # Inspection panels only. Original pixels drive the statistics.
   sam=Image.new('RGB',(3*340,2*250))
   dr=ImageDraw.Draw(sam)
   for i,(letter,v) in enumerate(ar.items()):
    l=i%3*340;t=i//3*250
    patch=Image.fromarray(v).crop((int(x)-85,int(y)-56,int(x)+85,int(y)+56)).resize((340,224),Image.Resampling.NEAREST)
    sam.paste(patch,(l,t+26))
    dr.text((l+3,t+3),f'{period}/{letter}/{f} ({x},{y})',font=ImageFont.load_default(size=15))
   sam.save(out/'tmp'/f'{period}-{f[:-4]}-peak.jpg',quality=98,subsampling=0)
   gray=Image.fromarray(ar['K']).convert('L').point(lambda a:a*0.6).convert('RGB')
   pixels=np.array(gray)
   pixels[d>0]=[255,65,85];pixels[d>=8]=[250,255,0]
   Image.fromarray(pixels).resize((1200,844),Image.Resampling.LANCZOS).save(out/'tmp'/f'{period}-{f[:-4]}-mask.jpg',quality=98,subsampling=0)
if __name__=='__main__':run()
