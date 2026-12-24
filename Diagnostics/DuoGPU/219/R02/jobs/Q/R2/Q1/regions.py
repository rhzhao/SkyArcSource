import csv,os
from collections import defaultdict
from PIL import Image
import numpy as np
b=os.environ['B']
areas=defaultdict(list)
def reg(num,name,x0,y0,x1,y1):
 for d in ('Day','Dusk'):
  if isinstance(num,int):s='Survey';n=('%02d.png'%(num+14*(d=='Dusk')))
  else:s='Nora';n='Nora-'+num+'.png'
  areas[s,d,n].append((name,x0,y0,x1,y1))
reg(1,'cable_and_piers',2340,190,2852,599)
reg(1,'bridge_water',2270,600,2852,794)
reg(2,'distant_block',2360,580,2679,819)
reg(3,'buildings',0,1030,678,1269)
reg(3,'far_lakeshore',430,680,1210,900)
reg(4,'tower_shadow_water',1660,1140,2119,1549)
reg(5,'viaduct',1670,830,2219,1159)
reg(6,'stepped_bank',2070,435,2719,789)
reg(7,'back_block',2650,955,2852,1174)
reg(7,'pool_block',2290,1190,2679,1529)
reg(7,'pool_roofline',2290,1190,2580,1278)
reg(7,'pool_windows',2437,1335,2452,1350)
reg(7,'edge_sample_1',2553,1436,2570,1436)
reg(7,'edge_sample_2',2545,1495,2560,1495)
reg(7,'shore_boats_reflection',1980,1530,2529,1939)
reg(8,'bridge_reflection',0,0,689,289)
reg(9,'snow_runoff',55,964,569,1329)
reg(10,'island_reflection',510,523,1079,824)
reg(11,'split_islet',1970,1440,2459,1749)
reg(12,'port_rails',1140,476,1739,764)
reg(13,'arch_bridge',0,1330,529,1699)
reg(14,'curved_road',0,1600,324,1780)
reg(14,'residential',810,1220,1279,1489)
reg(14,'port_band',0,815,750,1070)
reg('01','port_gantry',0,1180,589,1509)
reg('01','rail_ends',470,1380,969,1799)
reg('01','station',890,1610,1529,1869)
reg('01','roof_cluster',1210,1110,1729,1449)
reg('01','old_wall',1790,935,2109,1259)
reg('01','back_water',950,595,1500,775)
reg('02','distant_tower',1070,370,1349,639)
reg('02','west_roofs',325,1270,834,1659)
reg('02','dome_and_roofs',850,1210,1540,1659)
reg('02','east_roofs',1600,1370,2089,1719)
reg('02','west_gables',550,1660,849,1909)
reg('02','east_gables',1620,1720,1939,1889)
reg('02','lake',150,690,1940,1010)
reg('03','west_tower',630,590,954,914)
reg('03','double_tower',2000,550,2359,834)
reg('03','bank_bridge_water',2320,900,2779,1319)
reg('03','entire_lower_strip',0,885,2852,2006)
reg('04','left_facades',0,760,494,1069)
reg('04','center_bank',1360,1630,2029,1929)
reg('04','west_bank',460,1600,889,1949)
reg('04','entire_lower_strip',0,1485,2852,2006)
reg('05','trees',300,0,599,199)
reg('05','low_floor_group',0,1650,614,1959)
with open('regions.csv','w') as f:
 w=csv.writer(f);w.writerow(['series','period','file','region','x0','y0','x1','y1','changed','max'])
 for s,d,n,eq in list(csv.reader(open('equivalence.csv')))[1:]:
  if (s,d,n) not in areas:continue
  A=[np.asarray(Image.open('/'.join((b,s,d,g[0],n)))) for g in eq.split()];assert 1<=len(A)<=2
  for key,x,y,r,t in areas[s,d,n]:
   delta=np.abs(A[0][y:t+1,x:r+1].astype('int16')-A[-1][y:t+1,x:r+1]).max(axis=2)
   w.writerow([s,d,n,key,x,y,r,t,np.count_nonzero(delta),delta.max()])
