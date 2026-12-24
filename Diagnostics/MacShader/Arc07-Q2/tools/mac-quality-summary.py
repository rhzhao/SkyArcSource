"""Join only the independent, classified comparisons after a full verification.
Never overwrite raw results. A same-run control is a diagnostic even if very fast."""
from pathlib import Path
from collections import Counter,defaultdict as dd
import csv,statistics as st
from persistence import read,write,P
def make():
 ver=read('run-verification.csv');ledger={v['name']:v for v in read('all-trials.csv')}
 pair={v['name']:v for v in read('echo-pairs.csv')}
 assert len(ver)==sum(v['status']=='complete'for v in ledger.values())
 assert len(set(v['name']for v in ver))==len(ver)
 assert all(v['classified']=='1' and v['success']=='1' and int(ledger[v['name']]['thermal'])<=(1 if v['role']=='image' else 0)for v in ver)
 policy={v['tag']:v['role']for v in read('final-roles.csv')}
 stat=dd(list);im=dd(list)
 for v in ver:
  name=v['name'];r=ledger[name];assert r['name']==v['name'] and r['status']=='complete'
  k=v['batch']
  if v['role']=='image':
   assert v['read']=='1' and name not in pair
   im[k].append(v);continue
  assert v['read']=='0' and r['read']=='0' and policy[v['tag']]==v['role'] and v['role'] in ('reference','control','candidate')
  assert (name in pair)==(v['role']!='reference')
  stat[k].append(v)
 print('eligible',Counter(v['role']for v in ver),'formal',Counter({k:sum(int(x['formal'])for x in ver if x['role']==k) for k in set(v['role']for v in ver)}))
 print('ledger',Counter(r['status']for r in ledger.values()))
 tr=[]; ar=[]; bg=[];fc=[]
 for k in sorted(stat):
  rr=stat[k];is_seq=rr[0]['seq']=='1'
  family=next(iter({v['tag'] for v in rr if v['role']=='reference'}))
  assert len({v['period']for v in rr})==1
  runs=[v for v in rr if v['role']=='reference']
  timeline=[ledger[v['name']]['start'] for v in rr];assert timeline==sorted(timeline)
  statrow=dict(batch=k,period=rr[0]['period'],seq=int(is_seq),arms=len(rr),references=len(runs),control=sum(v['role']=='control'for v in rr),candidates=sum(v['role']=='candidate'for v in rr),formal=sum(int(v['formal'])for v in rr),start=timeline[0],end=ledger[rr[-1]['name']]['end'],sample_max=max(int(ledger[v['name']]['samples']) for v in rr))
  tr.append(statrow)
  if not is_seq:continue
  assert min(int(v['formal'])for v in rr)==max(int(v['formal'])for v in rr)==400
  ii={v['run']:v for v in read(k+'-individual.csv')if v['zone']=='all'}
  assert set(ii)=={v['name']for v in rr}
  refg=[float(ii[r['name']]['gpu']) for r in runs]
  mm=min(refg);mx=max(refg)
  largest=max(abs(l-r)for l,r in zip(refg,refg[1:]))
  bg.append(dict(**statrow,F_type=family,min=round(mm,6),max=round(mx,6),max_minus_min=round(mx-mm,6),range_pct=round(100*(mx-mm)/mm,2),first_FF=round(abs(refg[0]-refg[1]),6),last_FF=round(abs(refg[-2]-refg[-1]),6),max_consecutive_F=round(largest,6),F_means_ms=' / '.join(f'{g:.3f}'for g in refg)))
  phases={r['run']:r for r in read('phase-checks.csv') if r['series']==k}
  for r in read(k+'-rollup.csv'):
   tag=r['tag'];zone=r['zone'];is_candidate=policy[tag]=='candidate'
   by=[v for v in rr if v['tag']==tag]
   assert len(by)==2
   a,b=(pair[v['name']]for v in by)
   assert [a['direction'],b['direction']]==['up','down']
   paired=[v for v in read(k+'-paired.csv')if v['tag']==tag and v['zone']==zone]
   assert len(paired)==2 and [v['run'] for v in paired]==[a['name'],b['name']]
   d=dict(batch=k,period=rr[0]['period'],tag=tag,role=policy[tag],zone=zone,n=r['n'],ref=r['F'],mean_gpu=r['candidate'],saved=r['gain'],pct=r['percent'],up=paired[0]['gpu_saved'],down=paired[1]['gpu_saved'],noise=r['cut'],screen=r['screen'],strict_noise=r['abs_cut'],abs_screen=r['abs_screen'],P95_saved=r['p95_gain'],P99_saved=r['p99_gain'],p95_alert=r['p95_alert'],p99_alert=r['p99_alert'],cpu_saved=r['cpu_gain'],cpu_shift=r['cpu_shift'],stable=r['stable'],peak_MiB=r['peak_mib'],peak_delta_MiB=r['peak_delta_mib'],first=a['name'],second=b['name'])
   if zone=='all':
    assert abs(float(r['gain'])-st.mean([float(a['gain_ms']),float(b['gain_ms'])]))<.000012
    for f in ['skip15_gain','skip30_gain','skip60_gain','slow30_gain']:
     d[f]=round(st.mean(float(phases[x['name']][f])for x in (a,b)),6)
   else:
    for f in ['skip15_gain','skip30_gain','skip60_gain','slow30_gain']: d[f]=''
   (ar if is_candidate else fc).append(d)
 assert len(ar)==5*sum(b['candidates'] for b in bg)//2
 assert len(fc)==5*sum(b['control'] for b in bg)//2
 write('test-dossier.csv',tr);write('baseline-span.csv',bg);write('mac-compare.csv',ar);write('mac-control-only.csv',fc)
 print('continuous',sum(v['arms']for v in bg),sum(v['formal']for v in bg),len(bg),'accepted groups')
 print('fixed',sum(v['arms']for v in tr if not v['seq']),sum(v['formal']for v in tr if not v['seq']))
 print('images',sum(len(b)for b in im.values()),sum(int(v['formal'])for a in im.values()for v in a))
 print('count with drift over .5ms across entire batch',sum(x['max_minus_min']>.5 for x in bg))
 print('candidate sets',len(ar)//5,'full mean',sum(x['zone']=='all' and x['screen']=='1' for x in ar),'strict',[(x['batch'],x['tag'])for x in ar if x['zone']=='all' and x['stable']=='1'])
if __name__=='__main__':make()
