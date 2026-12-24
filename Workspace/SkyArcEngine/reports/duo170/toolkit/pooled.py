"""Pool within-leg display intervals across valid runs of each release."""
import csv
from pathlib import Path
from collections import defaultdict
from math import ceil, isclose
ROOT=Path(__file__).resolve().parents[1]
inputs=[('169a',ROOT.parent/'duo166/timing169'), ('169b',ROOT.parent/'duo166/repeat169')]
inputs.extend((p.name,p) for p in sorted((ROOT/'evidence').glob('full*')))
with (ROOT/'summary.csv').open() as f:
    reference={(r['run'],r['group'],r['period']):r for r in csv.DictReader(f)}
groups=['城市八段','住宅与高楼','M 0.95–1.05','加速全段','全航线']
sample=defaultdict(list)
for tag,d in inputs:
    with (d/'flight.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if float(r['t'])>=0]
    for name in groups:
        durations=[]
        for a,b in zip(rows,rows[1:]):
            if a['id']!=b['id']:continue
            index=(int(a['id'])-1)%14+1
            if name==groups[0] and index not in (2,3,4,5,6,7,12,13):continue
            if name==groups[1] and index not in (6,7):continue
            if name in (groups[2],groups[3]) and index!=14:continue
            if name==groups[2] and not all(0.95<=float(r['mach'])<=1.05 for r in (a,b)):continue
            assert a['rt']==b['rt']==a['fx']==b['fx']=='1'
            delta=float(b['present_s'])-float(a['present_s'])
            assert delta>0
            durations.append(delta)
        ref=reference[tag,name,'合计']
        assert isclose(len(durations)/sum(durations),float(ref['fps']),abs_tol=.00051)
        assert sum(x>.067 for x in durations)==int(ref['over67ms'])
        sample[tag.removeprefix('full')[:3],name].extend(durations)
with (ROOT/'pooled.csv').open('w',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['build','group','seconds','intervals','fps','p95_ms','over67ms','over67ms_pct'])
    for (version,group),v in sample.items():
        cnt=sum(x>.067 for x in v)
        writer.writerow([version,group,round(sum(v),6),len(v),round(len(v)/sum(v),4),round(sorted(v)[ceil(.95*len(v))-1]*1000,4),cnt,round(cnt/len(v)*100,3)])
