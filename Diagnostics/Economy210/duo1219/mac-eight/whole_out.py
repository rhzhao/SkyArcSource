from pathlib import Path
import statistics as st,csv,os,collections as co
d=Path(os.environ['D']);r=Path(os.environ['R'])
data=list(csv.DictReader((d/'whole/raw.csv').open()))
legs=[9,8,6,5,8,5,7,5,5,5,5,5,5,12]
assert len(data)==sum(legs)*30*3*2*2,len(data)
print('Samples',len(data),'per route each',sum(legs)*30)
bins=co.defaultdict(list)
for a in data:
 n=int(a['id']);arm=a['arm'];rep=int(a['rep']);key=(n,arm,rep)
 assert arm in 'ERB' and rep in [0,1] and 1<=n<=28
 assert int(a['k'])==len(bins[key]) and abs(float(a['t'])-int(a['k'])/30)<1e-5
 assert a['stream']=='0' and 0<float(a['gpu_ms'])<200
 m=int(a['mask']);assert (m&24)==((8 if n<=14 else 24) if arm=='B' else 0)
 assert arm!='E' or m in (0,1)
 bins[key].append(a)
assert len(bins)==28*6 and all(len(x)==legs[(n-1)%14]*30 for (n,arm,rep),x in bins.items())
for n in range(1,29):
 assert all([x['eye_y'] for x in bins[n,arm,rep]]==[x['eye_y'] for x in bins[n,'E',0]]for arm in 'ERB'for rep in (0,1))
def entry(ids,label):
 rows={'group':label,'n_legs':len(ids),'samples_per_arm':sum(len(bins[n,'E',0])*2 for n in ids)}
 for arm in 'ERB':
  xx=[x for n in ids for rep in [0,1]for x in bins[n,arm,rep]]
  ts=[float(x['gpu_ms'])for x in xx]
  rows[arm]=round(st.mean(ts),4)
  rows[arm+'_p50']=round(st.median(ts),4)
  rows[arm+'_p95']=round(st.quantiles(ts,n=100,method='inclusive')[94],4)
  for j,k in enumerate(['district','leaf','mirror']):
   rows[arm+'_'+k]=sum(int(x['mask'])>>j&1 for x in xx)
  for rep in (0,1):rows[arm+str(rep)]=round(st.mean(float(x['gpu_ms'])for x in xx if int(x['rep'])==rep),4)
 for a,b in ['BE','RE','BR']:
  rows[a+b+'_pct']=round(100*(1-rows[b]/rows[a]),2)
 return rows
allrows=[entry([i],f'{i:02} '+bins[i,'E',0][0]['name'])for i in range(1,29)]
for offset in (0,14):
 for name,ids in [('all',list(range(1,15))),('city',[2, 3, 4, 5, 6, 7, 12, 13])]:
  row=entry([k+offset for k in ids],('day' if offset==0 else 'dusk')+'-'+name); allrows.append(row);print(row)
with (r/'route.csv').open('w')as f:
 w=csv.DictWriter(f,fieldnames=list(allrows[0]));w.writeheader();w.writerows(allrows)
