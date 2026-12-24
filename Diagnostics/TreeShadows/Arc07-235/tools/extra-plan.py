import csv
from pathlib import Path
D=Path(__file__).resolve().parents[1]
p=D/'checks/photo-plan.csv'
data=p.read_text()
assert 'sunship' not in data
(D/'checks/photo-plan.initial.csv').write_text(data)
with p.open('a') as f:
 w=csv.writer(f)
 for k,(view,label,position) in enumerate([
 ('sunship','低太阳下的货轮',[575,148,2658,748,3,2582]),
 ('sunboat','东部海面小船',[1802,45,7415,1854,1,7357]),
 ('sunferry','东南外海客轮',[2621,60,8332,2708,4,8284]),
 ('canoes','湖面栈桥与小艇',[-7950,17+738,4889,-7936,738.2,4906]),
 ('suncoast','高岸向海投影',[2350,410,-9620,2734,3,-10199]),
 ('deck','驾驶舱与甲板',[675,59,2601,717,10,2540]),
 ]):
  for j,period in enumerate(['day','dusk']):
   for i,stage in enumerate(['Dev233','Dev235','A1234','A1236','noBoat','noHorizon','oldRange','repeated','raster234','raster236']):
    num=510+k*20+j*10+i
    w.writerow([num,f'{num}-{view}-{stage}-{period}.png',label,view,stage,period,*position])
