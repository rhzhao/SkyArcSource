import csv,statistics as statistics,collections
from pathlib import Path
p=Path("reports/isolation172")
rows=list(csv.DictReader((p/'images.csv').open()))
for arm in dict.fromkeys(r['variant'] for r in rows):
 z=[a for a in rows if a['variant']==arm]
 print(arm,' '.join('%s: %s %s %s'%(a['id'],a['changed'],a['gt8'],a['max']) for a in z), 'err',sum(float(a['mae']) for a in z)/len(z))
if (p/'motion.csv').exists():
 r=list(csv.DictReader((p/'motion.csv').open()))
 for kv in dict.fromkeys((a['id'],a['run'],a['variant'],a['measure'])for a in r):
  rows=[a for a in r if tuple(a[v] for v in ('id','run','variant','measure'))==kv]
  print(*kv,'n=',len(rows),'max=',max(int(a['max']) for a in rows),'changed=',max(int(a['changed']) for a in rows),'gt8',[int(a['gt8']) for a in rows],'mae',max(float(a['mae'])for a in rows))
