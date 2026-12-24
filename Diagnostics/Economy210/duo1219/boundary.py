from measure import *
from timecheck import run
out=[]
for p in (0,1):
 for a in 'ERB':
  if not list((D/f'timing/{a}{p}').glob('*/data/results.csv')):continue
  xs=rows(root('timing',a,p)/'flight.csv')
  for n in sorted(set(x['id'] for x in xs)):
   leg=[x for x in xs if x['id']==n]; pre=[x for x in leg if float(x['t'])<0]; measured=[x for x in leg if float(x['t'])>=0];no=sum(float(x['present_s'])<=0 for x in pre)
   ix=xs.index(measured[0]);cross='' if ix==0 or float(xs[ix-1]['present_s'])<=0 else round((float(measured[0]['present_s'])-float(xs[ix-1]['present_s']))*1000,3)
   ts=[float(x['present_s']) for x in pre if float(x['present_s'])>0]
   out.append(dict(id=n,arm=a,warmup=len(pre),no_stamp=no,warmup_max=round(max(((y-x)*1000 for x,y in zip(ts,ts[1:])),default=0),3) if pre else '',cross_ms=cross,first=float(measured[0]['t']),last=float(measured[-1]['t']),first_stream=measured[0]['streaming'],first_heat=measured[0]['thermal'],last_heat=measured[-1]['thermal']))
if len(out)==84:save('boundary.csv',sorted(out,key=lambda x:(x['id'],'ERB'.index(x['arm']))))
print('max shown after pre',max((x['cross_ms'] or 0,x['id'],x['arm']) for x in out))
print('pre no timestamp',[(x['id'],x['arm'],x['no_stamp']) for x in out if x['no_stamp']])
print('max pre',max((x['warmup_max'] or 0,x['id'],x['arm']) for x in out))
