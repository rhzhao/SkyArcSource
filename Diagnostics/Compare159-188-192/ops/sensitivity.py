"""Sensitivity check. Keep only whole, common flight segments, without splicing good frames into bad runs."""
from equal import *
sources=[('188','run1','archive'),('159','run1','cap-2112'),('159','full','control-uncounted'),('159','full2','control-uncounted'),('192','run1','archive'),('192','closing','uncounted'),('192','closing2','archive')]
sets={};scores=[];incidents=[];drop=set()
for v,f,typ in sources:
 a=D/'raw'/v/'native'/f/'timing'
 if f=='closing2' and not (a/'valid.json').exists():continue
 raw=a/'data/flight.csv'
 xs=flight(raw.parent)
 group_by=group([r for r in xs if r['t']>=0])
 assert list(group_by)==ids
 assert all(r['status']==4 and r['interrupted']==0 and r['rt']==1 and r['fx']==0 and r['quality']==2 and r['low_power']==0 for it in group_by.values() for r in it)
 for i,rs in group_by.items():
  if min(r['present_s'] for r in rs)<=0 or any(x['present_s']>=y['present_s'] for x,y in zip(rs,rs[1:])):drop.add(i)
  t=np.diff([r['gpu_end_s'] for r in rs])*1000
  incidents.append(dict(build=v,mode='native',run=f,type=typ,id=i,n=len(rs),missing=sum(r['present_s']<=0 for r in rs),
      gpu_gap_median=median(t),gpu_gap_p95=pct(t,.95),gpu_gap_peak=max(t),gpu_gap_gt100=sum(t>100),streaming_frames=sum(int(r['streaming']) for r in rs),drawable_p95=pct([r['drawable_ms'] for r in rs],.95)))
 sets[v,f,typ]=group_by
assert drop=={'12','13','14','28','42'},drop
for sub,keys in list(banks())[:6]:
 active=[i for i in keys if i not in drop]
 for (v,f,typ),g in sets.items():
    rows=[r for i in active for r in g[i]]
    d=reduce(rows)
    assert all(a['present_s']<b['present_s'] for a,b in zip(rows,rows[1:]))
    scores.append(dict(build=v,mode='native',run=f,type=typ,subset=sub,excluded='/'.join(i for i in keys if i in drop),
      n=len(active),fps=d['fps'],worst=d['worst_1s'],p95=d['p95'],p99=d['p99'],gpu_gap=d['gpu_gap_med_ms'],thermal1=sum(r['thermal']==1 for r in rows),thermal2=sum(r['thermal']==2 for r in rows)))
    if sub=='same-sun':print(v,typ,f,len(active),d['fps'],d['p95'],d['worst_1s'])
save('sensitivity',scores)
save('native-gaps',incidents)
