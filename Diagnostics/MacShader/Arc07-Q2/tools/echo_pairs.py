"""Read-only third arithmetic pass. Rebuild local paired deltas and tail metrics from GPU timestamps.
Compare with both independent E2/r3 and primary summary. Aborted/contaminated runs stay in original ledger.
Emits calculations and all flags; passing arithmetic says nothing about release or equivalence."""
import statistics as st, csv,sys,hashlib,math,json,collections,functools
from pathlib import Path
M=Path(__file__).resolve().parents[1];A=M/'analysis'
def read(p):
 with p.open(encoding='utf-8-sig')as f:return list(csv.DictReader(f))
def put(name,rs):
 with (A/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
@functools.lru_cache(None)
def raw(name):
 src=M/'runs'/name/'observed.csv';m=json.loads((M/'logs'/(name+'.json')).read_text())
 assert hashlib.sha256(src.read_bytes()).hexdigest()==m['files']['observed.csv']
 R=read(src);rr=[r for r in R if r['role']!='warm']
 assert all(r['role']=='time' and r['rt']=='true' and int(r.get('read_blits',0))==0 for r in rr)
 assert m['peak_heat']==0==max(max(int(r[k])for k in ('heat','heat_before')) for r in R)
 pts=collections.defaultdict(list);gpu=[];enc=[]
 for r in rr:
  g=(float(r['gpu_end'])-float(r['gpu_start']))*1000
  assert g>0 and abs(g-float(r['gpu_ms']))<.00005
  gpu.append(g);enc.append(float(r['cpu_ms']));pts[int(r['serial'])].append(g)
 seq=m.get('seq')
 if seq:assert list(pts)==list(range(211,611)) and len(gpu)==400
 else:assert len(pts)==19 and all(len(s)==7 for s in pts.values())
 def q(p):return sorted(gpu)[math.ceil(p*len(gpu))-1]
 return ({j:st.median(s) for j,s in pts.items()},q(.95),q(.99),max(gpu),sum(int(r['uploads'])for r in rr),sum(int(r['charged'])for r in rr),max(int(r['allocated'])for r in rr)/1048576,st.mean(enc))
def metadata():
 vs=read(A/'run-verification.csv'); complete={r['name']:r for r in read(A/'all-trials.csv')if r['status']=='complete'}
 assert {r['name'] for r in vs}==set(complete) and len(vs)==len(complete)
 assert all(r['success']=='1' and r['classified']=='1' and r['bracket_ok']==r['expected'] and r['role']!='blocked'for r in vs)
 return vs,complete
def compare():
 vs,complete=metadata()
 refs={}
 for p in sorted(A.glob('*-stats.csv')):
  for t in read(p):
   if t['zone']!='all' or t['tag'] in ('FF','e_F','e_a_R2C'):continue
   refs[t['run']]=(p.name,t['before'],t['after'],t['gain'],t['rep_p95_gain'],t['rep_p99_gain'],t['direction'])
 for p in sorted(A.glob('t2e?-special.csv')):
  for t in read(p):
   if t['zone']=='all':refs[t['deferred']]=(p.name,t['left'],t['right'],t['gpu_delayed_gain'],t['delayed_rep_p95_gain'],t['delayed_rep_p99_gain'],t['direction'])
 for p in sorted([*A.glob('seq*-paired.csv'),*A.glob('rep*-paired.csv')]):
  for t in read(p):
   if t['zone']!='all' or t['tag'] in ('FF','drift'):continue
   refs[t['run']]=(p.name,t['left'],t['right'],t['gpu_saved'],t['p95_saved'],t['p99_saved'],t['direction'])
 a=[v for v in vs if v['bracket_ok']=='1']
 assert set(refs)==set(v['name']for v in a),(set(refs)-set(v['name']for v in a),set(v['name']for v in a)-set(refs))
 output=[]
 for v in a:
  n=v['name']; fn,bef,aft,gain,p95,p99,direction=refs[n]
  proof=json.loads((A/'for-r3'/(n+'.json')).read_text());bi=proof['info']['bracket']
  assert v['before']==bi['before']==bef and v['after']==bi['after']==aft,(n,refs[n],v['before'],v['after'])
  x,y,z=[raw(u) for u in (bef,n,aft)]
  assert list(x[0])==list(y[0])==list(z[0]) and x[4:6]==y[4:6]==z[4:6],n
  vals=[(x[0][k]+z[0][k])/2-y[0][k] for k in y[0]];h=st.mean(vals)
  delta=lambda k:(x[k]+z[k])/2-y[k]
  issues=dict(delta_E2=round(abs(h-float(bi['all']['gain_ms'])),8),delta_main=round(abs(h-float(gain)),8),delta_p95=round(abs(float(p95)-delta(1)),8) if p95 else '',delta_p99=round(abs(float(p99)-delta(2)),8) if p99 else '')
  for m,i in [('p95',1),('p99',2),('max',3)]:
   dr=[bi['tails'][key][m] for key in ('before','run','after')]
   issues[m+'_check_E2']=max(abs(r[i]-e)for r,e in zip((x,y,z),dr))
  assert v['role'] in ('candidate','control')
  assert max(t for t in issues.values()if t!='')<.000012,(n,issues)
  output.append(dict(name=n,tag=v['tag'],role=v['role'],experiment=fn,before=bef,after=aft,period=v['period'],direction=direction,sequence=v['seq'],n=len(vals),gain_ms=h,gain_p95=delta(1),gain_p99=delta(2),n_faster=sum(s>0 for s in vals),beats_both=bi['all']['faster_than_both'],loses_to_both=bi['all']['slower_than_both'],overlaps=complete[n]['other_build'],upload_events=y[4],charged=y[5],peak_mib=y[6],max_gpu=y[3],cpu_mean=y[7],**issues))
 put('echo-pairs.csv',output)
 print('3-way timing comparisons',len(output),'on',len(complete),'accepted runs, largest mean mismatch in ms',max(max(d['delta_E2'],d['delta_main'])for d in output))
 print('Excluded classifications for committee, by code',collections.Counter(v['tag'] for v in vs if v['eligible_candidate']=='0' and v['read']=='0'))
 print('Uniquely flagged runs:',sum(v['flags']!='[]'for v in vs),'unproven',sum(v['unproven']!='[]'for v in vs))
if __name__=='__main__':compare()
