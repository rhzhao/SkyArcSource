from pathlib import Path
from statistics import median as m
import sys,os,csv,collections
for name in sys.argv[1:]:
 d=Path(os.environ['t'])/name/'data'
 rd=lambda n:list(csv.DictReader((d/n).open()))
 x={(int(r['id']),r['repeat']):float(r['f_ms']) for r in rd('stages.csv') if r['stage']=='Survey and flight'}
 y=collections.defaultdict(lambda:collections.defaultdict(list))
 for r in rd('flight.csv'):
  if int(r['rep'])>=3:y[r['id'],r['block']][int(r['slot'])].append(x.get((int(r['step']),r['rep']),-999))
 print(name)
 for i in dict.fromkeys(i for i,b in y):
  print(i,end=' ')
  for (n,b),z in y.items():
   if i!=n:continue
   a,c,e,f=[m(z[k])for k in range(4)]
   print('%s:%+.1f(%.1f)'%(b,(a+f-c-e)/2,abs(f-a)),end=' ')
  print()
