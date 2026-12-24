import csv,hashlib,json,sys
from pathlib import Path
def rows(p):
 with p.open(newline='')as f:return list(csv.DictReader(f))
def ck(v,m):
 if not v:raise ValueError(m)
def compare(main,peer):
 mx={};tally={}
 a={(x['run'],int(x['cut_ms'])):x for x in rows(main/'runs.csv')}
 b={(x['block'],int(x['cut_ms']),x['metric']):x for x in rows(main/'paired.csv') if x['scope']=='first_valid_per_order' and x['candidate']=='F'}
 seen=set();matched=set()
 def add(n,m,y):
  d=abs(float(m)-float(y));mx[n]=max(d,mx.get(n,0));tally[n]=tally.get(n,0)+1
  ck(d<.000001,(n,d,m,y))
 for r in rows(peer/'offsets.csv'):
  i=(r['run'],int(float(r['skip_s'])*1000));q=a[i];ck(i not in seen,'dupe');seen.add(i)
  ck(all(r[k]==q[k] for k in 'arm build block slot p q'.split()),'identity')
  for k,h in zip('retained fps worst first_worst_s ties last_worst_s p95_ms p99_ms max_ms uploaded_frames upload_count'.split(),'frames fps worst first_min_t ties last_tied_start p95_ms p99_ms longest_ms upload_frames uploads'.split()):
   add(k,r[k],q[h])
  add('charged_MiB',r['charged_mib'],int(q['charged_bytes'])/1048576)
 for r in rows(peer/'pairs.csv'):
  for k in ['fps','worst','p95_ms','p99_ms','max_ms']:
   i=(r['block'],int(float(r['skip_s'])*1000),'longest_ms' if k=='max_ms' else k)
   q=b[i];ck(i not in matched,'dupe');matched.add(i);ck(set(r['aa'].split('|'))==set(q['controls'].split('|')),'noise')
   for f in ('A','F','gain','N'):add('pair_'+f,r[k+'_'+f],q['B' if f=='F' else f])
 ck(seen==set(a) and matched==set(b),'coverage')
 return dict(runs_windows=len(seen),group_metric_windows=len(matched),counts=tally,max_abs=mx,peer=str(peer),hashes={k:hashlib.sha256((peer/k).read_bytes()).hexdigest()for k in ['offsets.csv','pairs.csv','recompute.py']})
if __name__=='__main__':
 a,b=map(Path,sys.argv[1:]);res=compare(a,b)
 with (a/'crosscheck.json').open('x')as f:json.dump(res,f,indent=2)
 print(res['runs_windows'],res['group_metric_windows'],sum(res['counts'].values()),max(res['max_abs'].values()))
