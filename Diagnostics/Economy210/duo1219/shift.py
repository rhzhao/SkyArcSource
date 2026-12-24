from measure import *
from cells import grid
out=[]
for p in (0,1):
 for a in 'ERB':
  if not list((D/f'timing/{a}{p}').glob('*/data/results.csv')): continue
  f=rows(root('timing',a,p)/'flight.csv')
  for shift in [0,48,96,144]:
   def key(q):return grid(float(q['x'])+shift),grid(float(q['z'])+shift)
   items=[]; cnt=0
   for i,q in enumerate(f):
    if q['city']!='1' or float(q['t'])<0 or key(q)==key(f[i-1]): continue
    nbr=f[i-3:i+3]
    if len(nbr)!=6 or any(z['id']!=q['id'] or float(z['t'])<0 or z['thermal']!=q['thermal'] for z in nbr):continue
    if any(abs(abs(float(z[k])+shift)%192-96)<.001 for z in nbr[2:4] for k in ('x','z')):continue
    if any(key(z)!=key(nbr[0]) for z in nbr[:3]) or any(key(z)!=key(q) for z in nbr[3:]):continue
    delta=[1000*(float(y['gpu_end_s'])-float(x['gpu_end_s'])) for x,y in zip(nbr,nbr[1:])]
    if min(delta)<=0:raise ValueError
    items.append(delta[2]-st.median(delta[:2]+delta[3:]))
    cnt+=1
   row=dict(period=p,arm=a,shift_m=shift,n=cnt,med_delta_ms=round(st.median(items),3),gt_05ms=sum(v>.5 for v in items))
   out.append(row);print(*row.values())
if len(out)==24:save('shift.csv',out)
