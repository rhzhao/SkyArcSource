from measure import *
raw=rows(D.parent/'whole/raw.csv')
hits=rows(R/'grid-samples.csv')
out=[]
for p in (0,1):
 for a in 'ERB':
  ev=[r for r in hits if int(r['period'])==p and r['arm']==a]
  f=rows(root('timing',a,p)/'flight.csv')
  stamped={(r['id'],r['t']):float(f[i-1]['t']) for i,r in enumerate(f)}
  for e in ev:
   n=e['id']; t=float(e['t']); start=stamped[n,e['t']]
   windows=[]
   for rep in ('0','1'):
    target=a if a!='B' else 'E'
    edges=[r for r in raw if r['id']==n and r['arm']==target and r['rep']==rep and int(r['mask'])&1]
    same=[o for o in edges if float(o['t'])>=start-.00001 and float(o['t'])-1/30<=t+.00001]
    windows.append([r['k'] for r in same])
   assert windows[0]==windows[1] and len(windows[0])<=1,windows
   out.append(dict(id=n,arm=a,phone_prev=start,phone_t=t,mac_ref=target,mac_k=windows[0][0] if windows[0] else '',overlap=int(bool(windows[0])),gpu_delta=e['gpu_delta'],display_delta=e['interval_delta']))
  print(p,a,len(ev),sum(k['overlap'] for k in out[-len(ev):]),'display >0.5ms',sum(float(k['interval_delta'])>.5 for k in ev), 'ms', st.median(float(k['interval_delta']) for k in ev))
  if a=='E':
   print('per leg',[(n,len(q),round(st.median(float(k['gpu_delta']) for k in q),2)) for n in sorted(set(k['id'] for k in ev)) for q in [[k for k in ev if k['id']==n]]])
   print('Mac district redraw count',collections.Counter(k['id'] for k in raw if k['arm']==a and k['rep']=='0' and int(k['mask'])&1 and (int(k['id'])-1)//14==p))
print([k for k in out if not k['overlap']][:5])
save('crosscheck.csv', sorted(out,key=lambda x:(x['id'],'ERB'.index(x['arm']),x['phone_t'])))
