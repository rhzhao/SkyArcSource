"""Group the coded main-view 217 pixels. Count samples, not time or rays executed."""
from package_217 import D,save_csv
import csv,sys
from collections import defaultdict
from statistics import median
root=D/'stock'
def read(f):
 with (root/f).open() as h:return list(csv.DictReader(h))
use='cbd-delta.csv' if 'delta' in sys.argv else 'cbd-mask.csv'
by=defaultdict(dict)
for r in read(use):
 frame=int(r.pop('frame'));r.pop('t')
 group=r.pop('group');assert group not in by[frame]
 by[frame][group]={k:int(v) for k,v in r.items()}
assert len(by)==81
rows=[]
for frame,groups in by.items():
 assert len(groups)==12 and sum(g['pixels'] for g in groups.values())==1536*1081
 for tag,scope in [('lake',{'lake7'}),('glass',{'facade32','facade37','facade63','curtain59','tower1_5','procedural','part8'}),('other',{'sky49','Kovik54_58','river31'}),('rest',{'unused'})]:
  totals={k:sum(groups[c][k] for c in scope) for k in groups['lake7']}
  if scope!={'unused'}:
   assert totals['pixels']==totals['queries']+totals['skipped']
   assert totals['queries']==sum(totals[k] for k in ['city','terrain','aircraft','miss'])
   assert totals['weighted']<=totals['queries']
  rows.append(dict(frame=frame,t=frame/30,scope=tag,**totals))
if 'delta' in sys.argv:
 a=read('cbd-mask.csv');b=read(use)
 assert all(all(y[k]==v for k,v in x.items()) for x,y in zip(a,b)) and len(a)==len(b)
 save_csv(root/'cbd-total.csv',rows)
for r in rows:
 if r['frame'] in {150,264,394,429,448,458,504,549,600} and r['scope'] in ['lake','glass']:
  print(r['frame'],r['scope'],*(r.get(k,'') for k in ('pixels','queries','city','terrain','miss','different_id','weighted',r['scope']+'_stable')))
print('unclassified max',max(g['unused']['unclassified'] for g in by.values()))
