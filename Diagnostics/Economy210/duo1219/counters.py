from measure import *
samples=collections.defaultdict(dict)
for r in rows(R/'stage-samples.csv'):
 k=r['id'],r['arm'],int(r['repeat'])
 samples[k][r['stage']]=float(r['f_start_ms']),float(r['f_start_ms'])+float(r['f_ms'])
counter=[]
for i in range(1,29):
 for a in 'ERB':
  n=f'{i:02}'
  fs=[samples[n,a,j] for j in range(1,9)]
  stage=[stages['Edge AA and grade'][1] for stages in fs]
  gap=[stages['Composite'][0]-x for stages,x in zip(fs,stage)]
  drift=100*(stage[-1]/stage[0]-1)
  counter.append(dict(id=n,arm=a,first=round(stage[0],4),last=round(stage[-1],4),first_gap=round(gap[0],4),last_gap=round(gap[-1],4),delta_pct=round(drift,2),span_pct=round((max(stage)/min(stage)-1)*100,2),**{f'rep{j+1}':round(x,4) for j,x in enumerate(stage)}))
save('counter-drift.csv',counter)
for x in sorted(counter,key=lambda v:-abs(v['delta_pct']))[:5]:print(x)
