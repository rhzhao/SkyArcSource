from audit import *
from itertools import groupby
zones={1:[('arch_centre',2508,915,2550,942),('seam',2670,1270,2853,1360),('oldtown_peak',2000,1065,2030,1105)],2:[('front_gable_apex',618,1706,646,1725),('roof_behind_dome',1135,1270,1280,1320),('wall_turrets_and_gate',583,1112,703,1244),('spire',2150,1740,2255,1880)],3:[('water_and_mirror',0,1027,2853,2007),('tower_outer_edge',2048,565,2068,654)],4:[('water_and_road',0,1749,2853,2007),('left_tower_vertical_side',486,610,510,766),('left_roof_line',485,556,760,569)],5:[('main_forest',0,102,2853,2007)]}
with (out/'profiles.csv').open('w') as fp:
 w=csv.writer(fp);w.writerow('set file tag x0 y0 x1_excl y1_excl pixels maxDelta spanX spanY'.split())
 for (g,f),d in groups.items():
  if not g.startswith('Nora'):continue
  for tag,x0,y0,x1,y1 in zones[int(f[-5])]:
   reg=[]
   for a,h in d.items():
    if h in list(d.values())[:list(d).index(a)]:continue
    reg.append(np.asarray(get(g,f,a).crop((x0,y0,x1,y1)).convert('RGB')))
   di=(np.maximum.reduce(reg)-np.minimum.reduce(reg)).max(axis=2)
   y,x=np.nonzero(di)
   w.writerow([g,f,tag,x0,y0,x1,y1,len(x),di.max(),len(set(x)),len(set(y))])
