from detail import *
from inspect_q import *
def panel(scene,ns,boxes,tag):
 w,h=boxes[0][2]-boxes[0][0],boxes[0][3]-boxes[0][1]
 sam=Image.new('RGB',(2*w,len(ns)*(h+25)))
 dr=ImageDraw.Draw(sam)
 for j,period in enumerate(['Day','Dusk']):
  for i,(n,bb) in enumerate(zip(ns,boxes)):
   g=scene+'/'+period
   f=f'frame-{n:04}.png' if scene in ['East','Dome'] else f'Nora-{n:02}.png'
   im=get(g,f,'K')
   dr.text((w*j,(h+25)*i),f'{g}/K/{f} {bb}',font=ImageFont.load_default(size=14))
   sam.paste(im.crop(bb),(w*j,(h+25)*i+25))
 sam.save(out/'tmp'/f'{tag}.jpg',quality=98,subsampling=0)
panel('East',[489,496,501,505,507],[(1370,y,1970,y+260) for y in [1300,1440,1540,1710,1747]],'East-0489-0507')
panel('Dome',[251,265,280],[(x,y,x+550,y+360) for x,y in [(1080,1220),(1050,1270),(1020,1330)]],'Dome-0251-0280')
panel('Nora',[1,1,2,2,3,4],[(2380,827,2780,1037),(2400,1160,2800,1370),(455,1590,855,1800),(500,1150,900,1360),(2430,902,2830,1112),(1660,1280,2060,1490)],'Nora-01-04')
regions={1:[('arch',2480,906,2580,955),('castle_water_seam',2670,1270,2853,1360),('riverside_path_end',2780,1080,2853,1170),('tower_tip',2430,1090,2540,1170),('river_north',2490,804,2550,900)],2:[('dome_crown',1140,1310,1470,1470),('portico',1470,1450,1580,1710),('old_roof',570,1630,710,1750)],3:[('right_bridge',2400,1027,2853,1140),('right_road',2400,976,2853,1027),('tower_window',2070,595,2098,628)],4:[('window',598,745,625,771),('road_ends',1720,1810,1880,1940),('road2',580,1750,770,1899)],5:[('tree_window',405,62,477,105)]}
with (out/'focus.csv').open('w') as wf,(out/'seam.csv').open('w') as sf:
 r=csv.writer(wf);s=csv.writer(sf)
 r.writerow('set file region x0 y0 x1_excl y1_excl pixels maxDelta nGE8 peak_x peak_y'.split())
 s.writerow('set file letter x peak_y_inclusive_below R_above G_above B_above R_below G_below B_below'.split())
 for (g,f),d in groups.items():
  if not g.startswith('Nora'):continue
  n=int(f[-5]);ar={a:np.asarray(get(g,f,a).convert('RGB')) for a in d}
  di=spread(list(ar.values()))
  for tag,x0,y0,x1,y1 in regions[n]:
   roi=di[y0:y1,x0:x1]
   iy,ix=np.unravel_index(roi.argmax(),roi.shape)
   r.writerow([g,f,tag,x0,y0,x1,y1,np.count_nonzero(roi),roi.max(),np.count_nonzero(roi>=8),x0+ix if roi.max() else '',y0+iy if roi.max() else ''])
  if n==1:
   for x in range(2680,2850,20):
    q=ar['K'][1280:1340,x-3:x+4].astype(int).mean(axis=1)
    i=abs(q[1:]-q[:-1]).max(axis=1).argmax()
    s.writerow([g,f,'K',x,1281+i,*q[i].round().astype(int),*q[i+1].round().astype(int)])
