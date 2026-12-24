from audit import *
from collections import Counter
from math import sqrt
regions={
 ('Nora',1):{'lake_highrises':(1630,585,1900,725),'old_town_shadows':(1850,1570,2740,1955),'jet_canopy':(1320,815,1470,930)},
 ('Nora',2):{'tower_reflections':(1600,690,1880,908),'dome_light_shadow':(1070,1300,1560,1700),'lake_left':(300,916,1000,1020)},
 ('Nora',3):{'lake_all_below':(0,1180,2853,2007),'tower_reflections':(2160,1080,2660,1570),'canopy':(1320,800,1510,910),'tower_facade':(646,625,943,946)},
 ('Nora',4):{'road_shadow_water':(0,1530,2853,2007),'shore_reflection':(1390,1835,2110,2007),'tower_windows_left':(0,720,196,990),'tower_behind_jet':(1240,645,1340,890),'canopy_core':(1365,837,1470,909)},
 ('Nora',5):{'treeline':(280,0,610,193),'rock_slope':(600,410,2130,645),'canopy_core':(1360,847,1460,896)},
 ('Survey',3):{'old_town':(0,1080,680,1210),'lagoon':(270,766,1130,886),'pond':(165,1770,525,1910),'canopy':(1380,753,1470,912)},
 ('Survey',4):{'tower_shadow_shore':(1490,1140,2110,1660),'long_shadow_lake':(145,1195,930,1490)},
 ('Survey',7):{'curved_facade':(2010,1245,2558,1510),'window_peak':(2427,1325,2459,1357),'rear_towers':(2430,970,2825,1200),'marina_water':(1980,1630,2640,2007),'water_glint':(1015,452,1340,599),'lower_shadows':(250,1420,1360,2007)},
 ('Survey',13):{'lake':(415,775,1035,975),'river_building_shadow':(630,1530,1280,1650),'coastal_glint':(590,200,859,370)}
}
def components(coords):
 pool=set(coords); result=[]
 while pool:
  pt=pool.pop(); comp=[pt]
  for x,y in comp:
   for xx in range(x-1,x+2):
    for yy in range(y-1,y+2):
     if (xx,yy) in pool: pool.remove((xx,yy));comp.append((xx,yy))
  result.append(sorted(comp))
 return sorted(result,key=lambda q:(-len(q),q[0]))
def bounds(pp):
 x,y=zip(*pp);return min(x),min(y),max(x)+1,max(y)+1
def inside(pt,box):
 x,y=pt;l,t,r,b=box
 return l<=x<r and t<=y<b
def values(pp,mag):
 if not pp:return [0,0,0,0,'','']
 peak=min(pp,key=lambda p:(-mag[p],p[1],p[0]))
 return [len(pp),sum(mag[p]>=8 for p in pp),sum(mag[p]>=16 for p in pp),mag[peak],peak,bounds(pp)]
rows=list(csv.DictReader(open('pairs.csv')))
writers=[]
for name,header in [('regions',['region','xyxy_excl','diff','ge8','ge16','peak','xy','diff_bbox']),('components',['rank_size','diff','ge8','ge16','peak','xy','diff_bbox']),('points',['x','y','max','rgb_a','rgb_b']),('summary',['diff','ge8','ge16','peak','xy','diff_bbox','components8','largest8','largest8_ge8','mean_signed_rgb_b_a'])]:
 file=open(name+'.csv','w');w=csv.writer(file)
 w.writerow(['scene','time','file','a_labels','b_labels']+header);writers.append(w)
reg,cc,pts,out=writers
masks={}
for key,g in groups.items():
 s,t,f=key
 if s=='Dome':continue
 num=int(f.removesuffix('.png').split('-')[-1])
 if s=='Survey' and t=='Dusk':num-=14
 a='K'; bs=[r['b'] for r in rows if (r['scene'],r['time'],r['file'])==key and r['a']==a and int(r['diff'])]
 b=bs[0] if bs else 'L'
 title=[s,t,f,''.join(i for i in g if i not in bs),''.join(bs) or '=']
 mag={};sign=[]
 if bs:
  A=get(key,a);Bimg=get(key,b)
  r1,r2,r3,alpha=ImageChops.difference(A,Bimg).split()
  d=ImageChops.lighter(ImageChops.lighter(r1,r2),r3)
  yy,xx=np.nonzero(np.asarray(d))
  for x,y in zip(xx.tolist(),yy.tolist()):
   p=(x,y);mag[p]=d.getpixel(p)
   va=A.getpixel(p)[:3];vb=Bimg.getpixel(p)[:3]
   sign.append([u-v for u,v in zip(vb,va)])
   pts.writerow(title+[x,y,mag[p],va,vb])
  assert len(mag)==int(next(r['diff'] for r in rows if (r['scene'],r['time'],r['file'])==key and r['a']==a and r['b']==b))
 masks[s,t,num]=mag
 comps=components(mag)
 for i,c in enumerate(comps):cc.writerow(title+[i+1]+values(c,mag))
 high=components([p for p in mag if mag[p]>=8])
 out.writerow(title+values(list(mag),mag)+[len(comps),len(comps[0]) if comps else 0,len(high[0]) if high else 0,tuple(np.mean(sign,axis=0).round(3).tolist()) if sign else ''])
 for name,box in regions.get((s,num),{}).items():
  reg.writerow(title+[name,box]+values([p for p in mag if inside(p,box)],mag))
with open('overlap.csv','w') as file:
 w=csv.writer(file);w.writerow(['scene','day_file_no','dusk_file_no','min_delta','day','dusk','common_xy'])
 for (s,t,i),ma in masks.items():
  if t!='Day':continue
  mb=masks[s,'Dusk',i]
  for k in (1,8,16,32):
   a={p for p in ma if ma[p]>=k};b={p for p in mb if mb[p]>=k}
   w.writerow([s,i,i if s=='Nora' else i+14,k,len(a),len(b),len(a&b)])
