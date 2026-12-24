import csv,os,collections,itertools
from pathlib import Path
def load(path):
 with open(path) as fh:return list(csv.DictReader(fh))
out=open('summary.csv','w')
w=csv.writer(out)
w.writerow(['group','id','pair','count','different','peak_gt8','peak_gt32','peak_highest','n_highest','sum_n','sum_gt8','sum_gt32','sum_alpha'])
p=Path(os.environ['P'])
allstills=[]
for d in sorted((p.parent/'Raw').glob('photos-*')):
 rows=load(d/'data/flight.csv')
 allstills.extend(rows)
 print(len(rows), [tuple(s[k] for k in ('id','t','y','mach','scene')) for s in rows])
 print(set(tuple(r[k] for k in ['weather','quality','rt','fx','w','h','out_w','out_h','skips','interrupted','mist_test','full_mirror']) for r in rows))
for r in load(p/'Index.csv'):
 rec=next(a for a in allstills if a['id']==r['id'])
 assert r['scene']==rec['scene']
 if int(r['id'])<15:
  match=next(a for a in allstills if a['id']==str(int(r['id'])+14))
  assert all(rec[k]==match[k] for k in ['t','x','y','z','speed','mach','bank','yaw','pitch'])
for g in ('C','X'):
 d=Path(os.environ[g])
 raw=load(d/'raw.csv')
 print(g,len(raw),{tuple(row[k] for k in ['weather','vis','quality','frame','lib','arm','sea','pending','skip']) for row in raw})
 dif=load(d/'diff.csv')
 for i in ['14','28']:
  times=sorted(set(int(r['ms']) for r in dif if r['id']==i))
  print(g,i,len(times),times[0],times[-1])
  for pair in ['AA','BB','AB','AB2']:
   rows=[r for r in dif if r['id']==i and r['pair']==pair]
   vals=[g,i,pair,len(rows),sum(int(r['n'])!=0 for r in rows),sum(int(r['gt8'])>0 for r in rows),sum(int(r['gt32'])>0 for r in rows),max(int(r['peak']) for r in rows),max(int(r['n']) for r in rows),*[sum(int(r[k]) for r in rows) for k in ['n','gt8','gt32','alpha']]]
   w.writerow(vals);print(*vals)
  for t in times:
   same={r['pair']:r for r in dif if r['id']==i and int(r['ms'])==t}
   assert len(same)==4
   assert [r['arm'] for r in raw if r['id']==i and int(r['ms'])==t]==list('ABBA')
   for threshold in ['gt8','gt32']:
    assert sum(int(same[k][threshold]) for k in ['AA','BB'])==sum(int(same[k][threshold]) for k in ['AB','AB2'])
    assert min(int(same[k][threshold]) for k in ['AB','AB2'])==0
   if any(int(r['gt8']) for r in same.values()):
    print(t,[(k,r['gt8'],r['peak'],r['x'],r['y']) for k,r in same.items() if int(r['gt8'])])
out.close()
