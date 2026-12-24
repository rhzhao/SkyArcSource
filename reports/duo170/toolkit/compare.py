#!/usr/bin/env python3
"""Offline comparison. Reject diagnostics, mixed settings and incomplete legs."""
import csv, json
from pathlib import Path
import runpy
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parents[1]
ANALYZE = runpy.run_path(str(ROOT/'toolkit/duo-results.py'))['analyze']
PERIODS = ('白天', '黄昏', '落日', '夜间', '合计')
PHASES = ('全航线', '城市八段', '住宅与高楼', '加速全段', 'M 0.95–1.05', 'M 0.85–0.95', 'M 1.05–1.15')
EXPECTED = [f'{n:02d}' for n in range(1,57)]

def read(folder):
    if folder.name.startswith('full'):
        run=json.loads((folder/'run.json').read_text())
        assert run['mode']=='timing' and run['ids']==EXPECTED
        assert not run.get('mist_test') and not run.get('full_mirror')
        assert folder.name.startswith('full'+str(run['build']))
    with (folder/'flight.csv').open() as f:
        rows = list(csv.DictReader(f))
    assert list(dict.fromkeys(r['id'] for r in rows)) == EXPECTED
    for r in rows:
        if folder.name not in ('timing169','repeat169','full170') or 'mist_test' in r or 'full_mirror' in r:
            assert r['mist_test']=='0' and r['full_mirror']=='0'
        assert [int(r[k]) for k in ('quality','rt','fx','w','h','out_w','out_h','low_power','status','interrupted')] == [1,1,1,1536,1081,2853,2007,0,4,0]
        assert int(r['period'])==(int(r['id'])-1)//14
        assert int(r['city'])==int((int(r['id'])-1)%14+1 in (2,3,4,5,6,7,12,13))
    rows = [{k:v if k in ('id','scene') else float(v) for k,v in r.items()} for r in rows if float(r['t'])>=0]
    assert list(dict.fromkeys(r['id'] for r in rows)) == EXPECTED
    assert all(0<a['present_s']<b['present_s'] for a,b in zip(rows,rows[1:]))
    for n in range(14,57,14):
        speeds=[r['speed'] for r in rows if int(r['id'])==n]
        assert min(speeds)==200 and max(speeds)==400
    return rows

def write(name, rows):
    with (ROOT/name).open('w', newline='') as f:
        out = csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)

def compare():
    results, legs, meta = [],[],[]
    inputs = [('169a',ROOT.parent/'duo166/timing169'),('169b',ROOT.parent/'duo166/repeat169')]
    inputs.extend((d.name, d) for d in sorted((ROOT/'evidence').glob('full*')))
    for tag,d in inputs:
        selected=read(d)
        g=defaultdict(list)
        per_leg=defaultdict(list)
        t=Counter(int(r['thermal']) for r in selected)
        meta.append(dict(run=tag,count=len(selected),normal=t[0],fair=t[1],serious=t[2],critical=t[3]))
        for r in selected:
            p=int(r['period'])
            leg=(int(r['id'])-1)%14+1
            m=r['mach']
            per_leg[r['id']].append(r)
            groups=[0]
            if r['city']: groups.append(1)
            if leg in (6,7): groups.append(2)
            if leg==14:
                groups.append(3)
                if .95<=m<=1.05: groups.append(4)
                if .85<=m<.95: groups.append(5)
                if 1.05<m<=1.15: groups.append(6)
            for group in groups:
                for period in [p,4]:
                    g[group,period].append(r)
        for (group,period),rs in sorted(g.items()):
            stats=ANALYZE(rs)
            assert not stats['bad_gpu'] and not stats['missing']
            gaps=[(b['present_s']-a['present_s'])*1000 for a,b in zip(rs,rs[1:]) if a['id']==b['id']]
            results.append(dict(run=tag,group=PHASES[group],period=PERIODS[period],**stats,
                                over50ms=sum(v>50.5 for v in gaps),over67ms=sum(v>67. for v in gaps)))
        for n,rs in per_leg.items():
            legs.append(dict(run=tag,id=n,period=PERIODS[int(rs[0]['period'])],scene=rs[0]['scene'],**ANALYZE(rs)))
        print(tag,len(selected),t,[(x['group'],x['fps'],x['worst_1s'],x['p95']) for x in results if x['run']==tag and x['period']=='合计' and x['group'] in PHASES[1:5]])
    write('summary.csv',results)
    write('legs.csv',legs)
    write('thermal.csv',meta)

if __name__=='__main__':compare()
