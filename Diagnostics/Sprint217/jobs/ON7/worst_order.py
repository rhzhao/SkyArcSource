"""ON7: worst-second location vs capture order (reads Nora Audit/verified/windows.csv)."""
import csv
from collections import defaultdict
N='/Volumes/SkyArcStorage/Deliveries/Sprint217/Nora/'
m=defaultdict(lambda: defaultdict(lambda:99)); heat={}
for r in csv.DictReader(open(N+'Audit/verified/windows.csv')):
    k=r['run']; i=r['anchor_id']; c=int(r['count']); m[k][i]=min(m[k][i],c); heat[k]=(r['period_name'])
for k in sorted(m, key=lambda s:s.split('-')[3]):
    print(k.split('-')[3], heat[k], ' '.join(f"{i}:{m[k][i]}" for i in sorted(m[k])))
