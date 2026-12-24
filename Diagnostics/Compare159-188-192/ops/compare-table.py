from equal import *
def collect(label):
    raw=read(B/'data'/f'{label}runs.csv')
    allrows=[]
    for r in raw:
        if r['capture']!='timing':continue
        v,m,tag=r['build'],r['mode'],r['run']
        measured=flight(Path(r['raw']).parent)
        for scope in ('all','same-sun','1','2','3','4','city'):
            ns=dict(banks())[scope]
            a=[x for x in measured if x['id'] in ns]
            t=[x for x in a if x['t']>=0]
            g=group(t)
            assert len(g)==len(ns)
            cols=dict(build=v,mode=m,run='closing' if label=='closing-' else tag,source_run=tag,subset=scope,frames=len(t),heat1=sum(x['thermal']==1 for x in t),
                        heat2=sum(x['thermal']==2 for x in t),heat3=sum(x['thermal']==3 for x in t),
                        allocated_peak_all_mib=max(x['allocated_bytes'] for x in a)/2**20,
                        allocated_peak_measured_mib=max(x['allocated_bytes'] for x in t)/2**20)
            p=reduce(t);cols.update(p)
            lows=[i for i,row in g.items() if reduce(row)['worst_1s']==p['worst_1s']]
            cols['low_shots']='/'.join(lows)
            cols['display_intervals']=len(t)-len(g)
            cols['over_101ms']=sum(1 for f in g.values() for x,y in zip(f,f[1:]) if y['present_s']-x['present_s']>.101)
            allrows.append(cols)
    return allrows
rows=[]
for lab in ('','matched-','closing-'):
 if (B/'data'/f'{lab}runs.csv').exists():rows.extend(collect(lab))
save('table',rows)
