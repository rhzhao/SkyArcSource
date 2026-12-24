"""Build an index of the fixed 19-pose measurements, strictly separate from flights.
Preserve the earlier sensitivity-only observations and never promote a control."""
import collections as co, statistics as st,csv
from persistence import P,read,write
def index():
 rows=read('echo-pairs.csv')
 pairs={r['name']:r for r in rows if r['sequence']=='0'}
 assert 2*len(pairs)==len(set(pairs))*2
 fam={r['name']:r['tag']for r in read('run-verification.csv') if r['role']=='reference'}
 allruns=co.defaultdict(list)
 for r in pairs.values():
  assert r['n']=='19' and r['role'] in {'control','candidate'}
  assert fam[r['before']]==fam[r['after']] and (fam[r['before']]=='e_F')==(r['tag']=='e_a_R2C')
  group=r['experiment'].rsplit('-',1)[0]
  allruns[group,r['period'],r['tag'],r['role'],fam[r['before']]].append(r)
 out=[];a_e=[]
 for (group,period,t,kind,ref),runs in sorted(allruns.items()):
  assert len(runs)==2 and {r['direction'] for r in runs}=={'up','down'},(group,t,runs)
  up,down=sorted(runs,key=lambda r:r['direction']=='down')
  def ave(k):return round(st.fmean(float(x[k])for x in runs),7)
  decision='control' if kind=='control' else 'sensitivity' if group.startswith('t2solo') else 'same-mode-only' if group.startswith('t2e') else 'paired'
  d=dict(batch=group,period=period,tag=t,role=kind,reference=ref,scope=decision,per_direction_poses=19,per_direction_frames=133,up=up['name'],down=down['name'],ms_up=round(float(up['gain_ms']),7),ms_down=round(float(down['gain_ms']),7),ms_average=ave('gain_ms'),P95_saved=ave('gain_p95'),P99_saved=ave('gain_p99'))
  if ref=='e_F':
   special=[x for x in read(group+'-special.csv')if x['zone']=='all']
   assert len(special)==2 and set(z['deferred'] for z in special)=={r['name'] for r in runs}
   for z in special:
    before=float(z['gpu_ordinary_gain']);after=float(z['gpu_delayed_gain'])
    assert abs(after-before-float(z['gpu_increment']))<1e-5
    a_e.append(dict(batch=group,period=period,direction=z['direction'],ordinary_run=z['upfront'],delayed_run=z['deferred'],ordinary_vs_F=before,delayed_vs_e_F=after,net=after-before,F_shift=z['gpu_F_change'],delay_minus_ordinary_cpu_saved=z['cpu_increment'],upfront_binds=z['page_bind_ordinary'],delayed_binds=z['page_bind_delay'],rep_p95_delta=float(z['delayed_rep_p95_gain'])-float(z['ordinary_rep_p95_gain']),rep_p99_delta=float(z['delayed_rep_p99_gain'])-float(z['ordinary_rep_p99_gain'])))
   d.update(mean_cut='',mean_ok='',abs_cut='',abs_ok='',p95_warn='',p99_warn='',strict_ok='')
  else:
   r,=[x for x in read(group+'-summary.csv') if x['tag']==t and x['zone']=='all']
   assert abs(float(r['gain'])-d['ms_average'])<.000012 and abs(float(r['rep_p95_gain'])-d['P95_saved'])<.000012 and abs(float(r['rep_p99_gain'])-d['P99_saved'])<.000012
   d.update(mean_cut=r['cut'],mean_ok=r['screen'],abs_cut=r['abs_cut'],abs_ok=r['abs_screen'],p95_warn=r['rep_p95_alert'],p99_warn=r['rep_p99_alert'],strict_ok=r['stable'])
  d.update(source=up['experiment'])
  out.append(d)
 assert len(out)*2==len(pairs)
 write('fixed-decisions.csv',[r for r in out if r['role']=='candidate' and r['scope']!='sensitivity'])
 write('fixed-null.csv',[r for r in out if r['role']=='control' and not r['batch'].startswith('t2solo')])
 write('fixed-isolated-discard.csv',[r for r in out if r['batch'].startswith('t2solo')])
 write('bind-delta.csv',a_e)
 print('fixed',len(out),'by scope',co.Counter(x['scope']for x in out),'defer bridge',len(a_e))
if __name__=='__main__':index()
