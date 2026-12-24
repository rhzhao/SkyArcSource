from equal import *
p=D/'raw/159/native'
for lab in ('full','full2'):
 f=p/lab/'timing/data'
 if not (f/'flight.csv').exists():continue
 a=flight(f)
 t=[r for r in a if r['t']>=0]
 assert len(group(t))==56
 print(lab,len(t),[(x['id'],x['t']) for x in t if x['present_s']<=0])
 print('heat',collections.Counter(x['thermal'] for x in t),'gpu clocks',sum(x['gpu_end_s']<=x['gpu_start_s'] for x in t),'status',set(x['status'] for x in t))
 print('rt fx size',set((x['rt'],x['fx'],x['w'],x['h']) for x in t))
 print('motion',route_errors(t))
