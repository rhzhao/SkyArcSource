"""Reconcile two CPU readers and old/new analyses using fixed observations only."""
import csv,hashlib,io,itertools,json,os,sys
from collections import Counter
from pathlib import Path
P=Path(__file__).resolve().parent;D=P.parents[1];A=D/'analysis'
assert __debug__ and sys.dont_write_bytecode
def rows(p):
 with p.open(newline='')as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(p):
 seen=set()
 for line in p.read_text().splitlines():
  h,name=line.split('  ',1);assert name not in seen and sha(p.parent/name)==h,(p,name)
  seen.add(name)
 assert seen
def records(data):
 out={}
 for r in data:
  k=tuple(r[z]for z in ('run','serial','rep','tag'))
  assert k not in out
  out[k]=int(r['bytes']),r['sha']
 return out
reports=[]
for case,oldhash in [('main','9d628e54c417ea8c56643753bb24fb5cfa8fea68cd2522486ed3223f4f4eaab2'),('repeat','5901d301d8bc5226f088771a17d178ce72dbec1803bad7a6c893a53001517571')]:
 base=A/('observe-'+case);new=A/('w5final-'+case)
 assert sha(base/'results.sha256')==oldhash
 verify(base/'results.sha256');verify(new/'results.sha256')
 for file in ('changes','historical','counts','frames','fields'):
  assert sha(base/(file+'.csv'))==sha(new/(file+'.csv')),file
 tables={}
 for f,excepted in [('pairs',('color_changes','without_color_change')),('summary',('where_visible','where_invisible')),('overlap',('diagnostic','fields','glassL','glassR','rayL','rayR'))]:
  original,corrected=[rows(t/(f+'.csv'))for t in (base,new)]
  reduced=lambda table:[{k:v for k,v in z.items()if k not in excepted}for z in table]
  assert reduced(original)==reduced(corrected)
  tables[f]=corrected
 mask=Counter(t for r in tables['overlap']for t in r['fields'].split('+')if t)
 assert mask['miss_bound_city_echo']==(12 if case=='main'else 36)
 assert sum(r['diagnostic']=='C-control|surface-equal'for r in tables['overlap'])==6
 assert sum('selected_equal'in r['diagnostic']for r in tables['overlap'])==(0 if case=='main'else 8)
 assert mask['miss_bound_unknown']==0
 assert len(rows(new/'negative.csv'))>=65
 reports.append(dict(case=case,files=len(rows(new/'fields.csv')),pairs=len(tables['pairs']),masks=mask,unchanged=['changes','historical','counts','frames','fields','numerical pair and summary fields'],results=sha(new/'results.sha256')))
extra=D/'jobs/E2'
for p in ('r5','r5b'):verify(extra/p/'handoff.sha256')
collect=lambda file:rows(extra/'r5'/file)+rows(extra/'r5b'/file)
assert records(collect('files.csv'))==records(rows(new/'fields.csv'))
obs=collect('pairs.csv')
checks={(q['left']+'_'+q['rep_a'],q['right']+'_'+q['rep_b'],q['serial'],q['tag']):int(q['pixels'])for q in obs}
assert len(checks)==len(obs)
n=0;total=Counter()
for row in tables['pairs']:
 left,right=row['left'][:-2],row['right'][:-2]
 if left!=right and right=='obs4-W' and left!='obs2-W':continue
 n+=1
 for t in ['main','post','planar','mainZ','planarZ']+(list('abcde')if row['a']!=''else[]):
  k=row['left'],row['right'],row['serial'],t
  count=checks.pop(k,0)
  assert (count==int(row[t]) if len(t)>1 else int(count>0)==int(row[t])),(k,row,count)
  total[t]+=1
assert n==760 and not checks,(n,len(checks),list(checks)[:8])
z=[r for r in tables['overlap'] if r['kind']=='obs4-W' and r['serial']=='558' and r['left']=='obs4-W_0' and r['right']=='obs4-W_3']
assert len(z)==37 and sum(int(r['visible'])for r in z)==8
for r in z:
 a,b=([int(x,16)for x in r[v].split()]for v in ('before','after'))
 assert a[0]==b[0] and a[0]>>24==160 and a[8:14]==b[8:14]and a[8:10]==[0x80000000]*2 and a[10]>>30==1
 assert a[5:8]!=b[5:8]
 if r['visible']=='1':assert a[3]!=b[3] and a[14]!=b[14]
assert sum(r['before'].split()[14]!=r['after'].split()[14] for r in z)==36
print(json.dumps(dict(reports=reports,E2_observable_pairs=n,checks=total,verified_files=len(collect('files.csv')),independent_positive_rows=len(obs),not_E2_compared='F vs second W; C vs second W, 152 cross-process pairs, no claims',simultaneous=8),ensure_ascii=False,indent=2))

