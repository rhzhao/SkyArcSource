"""Separate sensitivity check. Does not modify the paired acceptance table."""
from pathlib import Path
import os,csv,statistics
root=Path(os.environ['D'])/'phone206'
def read(path):
    return list(csv.DictReader(path.open()))
out=[]
for p in read(root/'pairs.csv'):
    slots=[s for s in read(root/'slots.csv') if s['id']==p['id'] and s['label'][0]==p['group']]
    assert len(slots)==4 and ''.join(s['arm'] for s in slots)==p['sequence']
    if p['sequence']=='3003': slots=[slots[j] for j in [1,2,0,3]]
    else: slots=[slots[j] for j in [0,3,1,2]]
    fractions=[]
    for s in slots:
        frames=read(root/s['label']/s['run']/'data/flight.csv')
        weighted=0; duration=0
        for shot in ['20','21'] if s['id']=='core' else [s['id']]:
            f=[r for r in frames if r['id']==shot and float(r['t'])>=0]
            for a,b in zip(f,f[1:]):
                dt=float(b['present_s'])-float(a['present_s'])
                assert 0<dt<1.
                weighted+=dt*int(a['streaming'])
                duration+=dt
        assert duration>4
        fractions.append(100*weighted/duration)
    gap=abs(statistics.mean(fractions[:2])-statistics.mean(fractions[2:]))
    out.append(dict(**p,weighted_gap=round(gap,4),weighted_ok=int(gap<=10 and p['reason'] in ('','stream'))))
with (root/'sensitivity.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
for shot in ['20','21','core']:
    for condition,keep in [('primary',lambda x:x['valid']=='1'),('time-weighted',lambda x:x['weighted_ok']==1),('heat+drift',lambda x:x['reason'] in ('','stream')),('all complete',lambda x:True)]:
        group=[x for x in out if x['id']==shot and keep(x)]
        q=[x for x in group if x['sequence']!='0000'];aa=[abs(float(x['gain'])) for x in group if x['sequence']=='0000']
        print(shot,condition,'groups',''.join(x['group'] for x in q),'n',len(q),'aa',len(aa),'noise',round(max(aa),3),'ms',round(statistics.median(float(x['gain']) for x in q),3),'fps%',round(statistics.median(100*(float(x['base_ms'])/float(x['alt_ms'])-1) for x in q),2))
