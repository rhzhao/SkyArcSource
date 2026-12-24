"""Two nominally identical routes with/without skipped empty-page bindings.
Effects against each route's own F, plus direct policy difference. Never fit to the winner."""
from stats import *
from fixed_recap import receipts,per
def compare(period):
 n='t2e'+str(period)
 arms=[batch(n+order) for order in ('up','down')]
 guide=receipts(arms)
 data=[]
 for b in arms:
  for d in b:prim(d)
  assert len(b)==7
  u=next(r for r in b if r['tag']=='a_R2C')
  v=next(r for r in b if r['tag']=='e_a_R2C')
  norm=[r for r in b if r['tag']=='F']
  wait=[r for r in b if r['tag']=='e_F']
  assert len(wait)==2 and all(wait[0]['i']<q['i']<wait[-1]['i'] for q in [u,v])
  before=max((r for r in norm if r['i']<u['i']),key=lambda x:x['i'])
  after=min((r for r in norm if r['i']>u['i']),key=lambda x:x['i'])
  assert before['i']<v['i']<after['i']
  assert u['manifest']==v['manifest']
  for z in ('all','old','lake','east','rest'):
   poses=[s for s in u['poses'] if z=='all' or window(s)==z]
   if not poses:continue
   def avg(q,k):return st.mean(q[k][p] for p in poses)
   def gain(a,b,c,k):return (avg(a,k)+avg(b,k))/2-avg(c,k)
   row=dict(period=period,direction=guide[v['name']][1],zone=z,n=len(poses),upfront=u['name'],deferred=v['name'],left=wait[0]['name'],right=wait[1]['name'])
   for col,k in [('gpu','time'),('cpu','cpu')]:
    row[col+'_ordinary_gain']=gain(before,after,u,k)
    row[col+'_delayed_gain']=gain(*wait,v,k)
    row[col+'_same_shader']=avg(u,k)-avg(v,k)
    row[col+'_F_change']=(avg(before,k)+avg(after,k)-avg(wait[0],k)-avg(wait[1],k))/2
    row[col+'_increment']=row[col+'_delayed_gain']-row[col+'_ordinary_gain']
    row[col+'_drift_ordinary']=abs(avg(before,k)-avg(after,k))
    row[col+'_drift_delay']=abs(avg(wait[0],k)-avg(wait[1],k))
   for tag,d in [('ordinary',u),('delay',v)]:
    row['page_bind_'+tag]=st.mean(int(r['facade_binds']) for r in d['r'] if r['role']=='time' and int(r['serial']) in poses)
   for kind,flank,act in [('ordinary',[before,after],u),('delayed',wait,v)]:
    assert all(d['env'].get('MAC_DEFER')==act['env'].get('MAC_DEFER') for d in flank)
    row[kind+'_pair_abs']=st.mean(abs(flank[0]['time'][p]-flank[1]['time'][p]) for p in poses)
    base0,base1,subject=[per(d,set(poses)) for d in [*flank,act]]
    assert subject['reps']==base0['reps']==base1['reps']==7*len(poses)
    for metric in ('rep_p95','rep_p99','rep_max'):
     prefix=kind+'_'+metric
     row[prefix]=subject[metric]
     row[prefix+'_F']=(base0[metric]+base1[metric])/2
     row[prefix+'_gain']=row[prefix+'_F']-subject[metric]
     row[prefix+'_drift']=abs(base0[metric]-base1[metric])
   data.append(row)
 outcsv(A/(n+'-special.csv'),data)
 print(n,[(r['direction'],round(r['gpu_same_shader'],4),round(r['cpu_same_shader'],5),round(r['page_bind_delay'],2)) for r in data if r['zone']=='all'])
if __name__=='__main__':
 for k in sys.argv[1:]:compare(int(k))
