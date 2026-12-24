from measure import *
def grid(v):
 p=float(v)/192
 return int(math.copysign(int(abs(p)+.5),p))
out=[];detail=[]
for pp in range(2):
 for a in 'ERB':
  if not list((D/f'timing/{a}{pp}').glob('*/data/results.csv')):continue
  f=rows(root('timing',a,pp)/'flight.csv')
  def key(x):return grid(x['x']),grid(x['z'])
  med=st.median
  paired=[]
  for i,r in enumerate(f):
   if r['city']!='1' or float(r['t'])<0 or key(f[i-1])==key(r):continue
   nbr=f[i-3:i+3]
   if len(nbr)!=6 or any(z['id']!=r['id'] or float(z['t'])<0 or z['thermal']!=r['thermal'] for z in nbr):continue
   if any(abs(abs(float(z[k]))%192-96)<.001 for z in nbr[2:4] for k in ('x','z')):continue
   if any(key(z)!=key(nbr[0]) for z in nbr[:3]) or any(key(z)!=key(r) for z in nbr[3:]):continue
   def rel(field):
    v=[float(z[field]) for z in nbr]
    delta=[1000*(y-x) for x,y in zip(v,v[1:])]
    assert min(delta)>0
    return [delta[2],med(delta[0:2]+delta[3:])]
   ag,bg=rel('gpu_end_s');ap,bp=rel('present_s')
   paired.append(dict(period=pp,id=r['id'],arm=a,t=r['t'],heat=r['thermal'],stream=int(r['streaming']),quiet=1-int(any(z['streaming']=='1' for z in nbr)),gpu_ms=round(ag,4),neighbors_gpu_ms=round(bg,4),gpu_delta=round(ag-bg,4),interval_ms=round(ap,4),neighbors_interval=round(bp,4),interval_delta=round(ap-bp,4)))
  for cut in ('all','quiet'):
   sub=[x for x in paired if cut=='all' or x['quiet']]
   if not sub:continue
   data=dict(period=pp,arm=a,scope=cut,n=len(sub),**{k:round(med(r[k] for r in sub),3) for k in ('gpu_ms','neighbors_gpu_ms','gpu_delta','interval_ms','neighbors_interval','interval_delta')},slower_gpu=sum(r['gpu_delta']>.5 for r in sub))
   out.append(data);print(*data.values())
  detail+=paired
if len(out)==12:
 save('grid-samples.csv',sorted(detail,key=lambda x:(x['id'],'ERB'.index(x['arm']),float(x['t']))));save('grid.csv',out)
