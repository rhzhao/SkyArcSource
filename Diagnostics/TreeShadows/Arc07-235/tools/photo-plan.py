from pathlib import Path
import csv
D=Path(__file__).resolve().parents[1]
views=[
('freighter','外海货轮',-902,152,5351,-800,6,5180),
('tender','随浪船体',-3165,60,6040,-3100,5,5980),
('marina','港湾船群',-1410,151,4050,-1370,0,3870),
('island','海岛远望',500,1100,-4300,-500,100,-5640),
('cape','半岛岸线',1590,610,570,1640,15,-291),
('ridge','山岭谷地',-5660,1820,-14700,-5830,550,-16460),
('lee','高岸背坡',2380,780,-9380,2760,26,-10200),
('lake','山地湖面',-7850,1240,5600,-6800,738,4280),
('trees','中距林地',2310,810,7270,2340,100,6200),
('towers','远处楼群',3430,2685,1490,2790,20,-3100),
('garden','绿穹顶公园',2509,851,-2261,2591,21,-2571),
('nora','老城航段',0,0,0,0,0,0),
('mooring','低角度船舷',-3195,26,6002,-3106,5,5977),
('waterline','海湾低空',1940,310,-9010,2740,20,-10160),
('pines','林地交接',2210,702,6770,2310,73,6100),
('parked','停稳后',0,0,0,0,0,0),
('departure','再次起飞',0,0,0,0,0,0)]
with (D/'checks/photo-plan.csv').open('x') as f:
 out=csv.writer(f)
 out.writerow(['id','file','name','view','stage','period','x','y','z','tx','ty','tz'])
 for i,(v,n,*coords) in enumerate(views):
  for j,period in enumerate(['day','dusk']):
   for k,stage in enumerate(['Dev233','Dev235','A1234','A1236']):
    if i>=15 and not k%2:continue
    num=1+8*i+4*j+k
    out.writerow([num,f'{num:02}-{v}-{stage}-{period}.png',n,v,stage,period,*coords])
 for num,n in enumerate(['Duo主菜单','Duo试飞','Duo飞控','Duo调试','Duo左手','Duo折叠','Duo竖屏','Duo放大','Duo黄昏','Duo夜间','Duo内屏','Duo外屏','Duo停稳','Duo复飞','Mac操纵面板','Dev调试','A1调试'],151):
  out.writerow([num,f'{num:02}-ui.png',n,'ui','UI','na'])
 for i,(v,n,*coords) in enumerate(views[:15]):
  for j,period in enumerate(['day','dusk']):
   for k,stage in enumerate(['raster234','raster236']):
    num=171+4*i+2*j+k
    out.writerow([num,f'{num:02}-{v}-{stage}-{period}.png',n,v,stage,period,*coords])
 for i,(v,n,*coords) in enumerate(views[:15]):
  for j,period in enumerate(['day','dusk']):
   for k,stage in enumerate(['noBoat','noHorizon','oldRange','repeated']):
    num=231+8*i+4*j+k
    out.writerow([num,f'{num:02}-{v}-{stage}-{period}.png',n,v,stage,period,*coords])
 for num in range(360,384):out.writerow([num,f'{num:02}-panel.png','控制面板','panel','UI','na'])
 for i in range(51):
  for j,period in enumerate(['day','dusk']):
   num=401+2*i+j
   out.writerow([num,f'{num:02}-motion-{period}.png','海船相邻帧','motion','A1236',period])
