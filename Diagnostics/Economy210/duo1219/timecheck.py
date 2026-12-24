from measure import *
names=['白天','黄昏']
leg_duration=[9,8,6,5,8,5,7,5,5,5,5,5,5,12]
armorder='ERB'
def stats(shotRows):
 times=[];deltas=[];worst=[];lens=[];count=0
 for k,v in shotRows.items():
  t=[float(s['present_s']) for s in v]
  g=[(b-a)*1000 for a,b in zip(t,t[1:])]
  assert len(t)>2 and min(t)>0 and min(g)>0
  deltas.extend(g); count+=len(t)
  end=0
  for i,u in enumerate(t):
   if t[-1]-u<1: break
   while end<len(t) and t[end]<=u+1.0:end+=1
   worst.append((end-i-1,k,float(v[i]['t'])))
  times.extend([float(s['t']) for s in v])
  lens.extend(v)
 gaps=sorted(deltas)
 values=dict(frames=count,seconds=round(sum(gaps)/1000,3),fps=round(len(gaps)*1000/sum(gaps),3),p95=round(gaps[math.ceil(.95*len(gaps))-1],3),p99=round(gaps[math.ceil(.99*len(gaps))-1],3),longest=round(max(gaps),3),worst_1s=min(worst)[0],worst_leg=min(worst)[1],window_start_t=min(worst)[2],gt50=sum(g>50 for g in gaps),gt100=sum(g>100 for g in gaps),heat=heat(lens),stream=sum(int(r['streaming']) for r in lens),skips=sum(int(r['skips']) for r in lens),peak_mib=round(max(float(r['allocated_bytes']) for r in lens)/2**20,2))
 return values
def run(a,p,tag='',mode='timing'):
 d=root(mode,a,p,tag); raw=rows(d/'flight.csv');R0=rows(d/'results.csv')
 for q in raw:
  common(q,a)
  assert int(q['city'])==int(((int(q['id'])-1)%14+1) in (2,3,4,5,6,7,12,13))
  assert 0<float(q['gpu_start_s'])<float(q['gpu_end_s'])
 timed=[q for q in raw if float(q['t'])>=0]
 pre=[q for q in raw if float(q['t'])<0]; stamp=[float(q['present_s']) for q in timed]
 assert stamp[0]>0 and all(v>u for u,v in zip(stamp,stamp[1:]))
 keys=[f'{i+14*p:02d}' for i in (range(1,15) if mode=='timing' else [6,7])]
 assert list(dict.fromkeys(q['id'] for q in timed))==keys
 bins={n:[q for q in timed if q['id']==n] for n in keys}
 detail=[];daily=[]
 for n,lst in bins.items():
  idx=(int(n)-1)%14
  assert float(lst[0]['t'])<.3 and float(lst[-1]['t'])>leg_duration[idx]-.3
  for sec in range(leg_duration[idx]):
   sample=[q for q in lst if sec<=float(q['t'])<sec+1]
   assert sample
   ts=[float(q['present_s']) for q in sample]; gap=[(v-u)*1000 for u,v in zip(ts,ts[1:])]
   daily.append(dict(id=n,arm=a,t=sec,shown=len(ts),first_t=sample[0]['t'],last_t=sample[-1]['t'],med_interval_ms=round(st.median(gap),3),max_interval_ms=round(max(gap),3),heat=heat(sample),stream=sum(int(q['streaming']) for q in sample)))
 groups={k:[k] for k in bins}
 if mode=='timing':groups.update({'all':keys,'city':[n for n in keys if bins[n][0]['city']=='1'],'core':[n for n in keys if (int(n)-1)%14 in (5,6)]})
 for key,ids in groups.items():
  req=stats({n:bins[n] for n in ids})
  origin,=[r for r in R0 if r['id']==key and r['period']==names[p]]
  for k in ('frames','fps','p95','p99','longest','worst_1s'):
   assert abs(req[k]-float(origin[k]))<.002,(k,key,a,req[k],origin[k])
  detail.append(dict(id=key,period=p,arm=a,scene=origin['scene'],legs=len(ids),**req,encode_p95=origin['encode_p95'],drawable_p95=origin['drawable_p95'],stream_pct=origin['streaming_pct']))
 audit=dict(arm=a,period=p,run=d.parent.name,rows=len(raw),pre=len(pre),pre_missing=sum(float(x['present_s'])<=0 for x in pre),timed=len(timed),timed_missing=sum(x<=0 for x in stamp),thermal0=sum(q['thermal']=='0' for q in timed),thermal1=sum(q['thermal']=='1' for q in timed),thermal2=sum(q['thermal']=='2' for q in timed),thermal3=sum(q['thermal']=='3' for q in timed),sha256=hashlib.sha256((d/'flight.csv').read_bytes()).hexdigest())
 return detail,daily,audit
def main():
 records=[];T=[];audit=[]
 for p in range(2):
  for a in armorder:
   if not list((D/f'timing/{a}{p}').glob('*/data/results.csv')):continue
   detail,daily,e=run(a,p);records+=detail;T+=daily;audit.append(e)
   print(str(e['run']),e['pre_missing'],e['timed'],e['thermal1'],e['thermal2'])
   for x in detail[-3:]:print(*(x[k] for k in 'id arm fps worst_1s worst_leg p95 longest gt50 gt100 heat peak_mib'.split()))
 if len(audit)<6:return
 seq=lambda x:(x['period'],x['id'],armorder.index(x['arm']))
 save('runs.csv',sorted(audit,key=lambda v:v['run']))
 save('routes.csv',sorted((x for x in records if x['id'].isdigit()),key=seq))
 save('summary.csv',sorted((x for x in records if not x['id'].isdigit()),key=seq))
 save('seconds.csv',sorted(T,key=lambda x:(x['id'],x['t'],armorder.index(x['arm']))))
if __name__=='__main__':main()
