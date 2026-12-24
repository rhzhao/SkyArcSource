from measure import *
hits=rows(R/'grid-samples.csv'); fixed=rows(R/'before-fx.csv')
out=[]
for a in 'ERB':
 for i in (2,3,4,5,6,7,12,13):
  tup=dict(day=f'{i:02}',dusk=f'{i+14:02}',arm=a)
  for p in (0,1):
   n=f'{i+14*p:02}'; arm='dusk' if p else 'day'
   events=[float(r['t']) for r in hits if r['arm']==a and r['id']==n]
   f=[r for r in rows(root('timing',a,p)/'flight.csv') if r['id']==n]
   def ok(q):
    t=float(q['t'])
    return t>=0.3 and q['thermal']=='2' and q['streaming']=='0' and all(abs(t-j)>=.15 for j in events)
   filt=[1000*(float(r['gpu_end_s'])-float(v['gpu_end_s'])) for v,r in zip(f,f[1:]) if ok(v) and ok(r)]
   assert min(filt)>0
   tup[arm+'_n']=len(filt)
   tup[arm+'_med_ms']=round(st.median(filt),3)
   tup[arm+'_fixed']=float(next(j['med_before_fx'] for j in fixed if j['id']==n and j['arm']==a))
  for k in ('fixed','med_ms'):
   tup['ratio_'+k]=round(tup['dusk_'+k]/tup['day_'+k],4)
  out.append(tup)
 for k in ('fixed','med_ms'):print(a,k,'median ratio',st.median(x['ratio_'+k] for x in out[-8:]),'n=',min(min(x['day_n'],x['dusk_n']) for x in out[-8:]))
 print([(x['day'], x['ratio_med_ms']) for x in out[-8:]])
save('drift.csv',sorted(out,key=lambda v:(v['day'],'ERB'.index(v['arm']))))
