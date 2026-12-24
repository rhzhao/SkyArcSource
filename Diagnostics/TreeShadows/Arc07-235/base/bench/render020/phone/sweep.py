"""Moving serialized pass costs, including misses on the foliage map.
Report independent time axes. Never convert serialized timings into FPS."""
import argparse, csv, json, math, statistics as st, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from measure import FIXED, PASSES, require, write, read_csv, heat, sha

def analyze(path):
    log=(path/'launch.log').read_text()
    run=json.loads((path/'run.json').read_bytes())
    require(run['mode']=='sweep' and run['build']==191 and len(run['ids'])==len(run['arms'])==1,'not a 191 sweep')
    raw=(path/'data/flight.csv').read_bytes()
    stages=(path/'data/stages.csv').read_bytes()
    rows=read_csv(raw)
    require(f"Duo start mode=stages run={run['run']} legs=1" in log and
            f'Duo done rows={len(rows)} interrupted=false' in log and 'Apple A20 Pro GPU' in log and
            'SkyArc A1 Metal hardware RT • 4947196 triangles' in log and 'RT OFF' not in log, 'launch')
    frames={}
    for n,row in enumerate(rows):
        expect=dict(FIXED, id=run['ids'][0], variant=run['arms'], rep=str(n))
        require(all(row[k]==v for k,v in expect.items()),f'unexpected frame {n}')
        if not n:
            continue
        frames[n]=dict(batch=path.name, id=row['id'], arm=row['variant'], heat=row['thermal'], frame=n,
                       t=float(row['t']), stream=int(row['streaming']), foliage=0,
                       span_ms=(float(row['gpu_end_s'])-float(row['gpu_start_s']))*1000)
    for part in read_csv(stages):
        r=frames[int(part['repeat'])]
        name=PASSES[part['stage']]
        require(int(part['id'])==int(r['id']) and name+'_v' not in r, 'duplicate/mismatch')
        for k in 'vf':
            val=float(part[k+'_ms'])
            require(math.isfinite(val) and val>=0,'invalid counter')
            r[name+'_'+k]=val
        if name=='foliage': r['foliage']=1
    require(all('main_f' in r and 'compose_v' in r and r['span_ms']>0 for r in frames.values()), 'incomplete sweep')
    groups=defaultdict(list)
    for r in frames.values():
        if r['t']<0:continue
        for b in ('all',int(r['t'])): groups[r['heat'],b].append(r)
    summary=[]
    for (lvl,window),items in groups.items():
        row=dict(batch=path.name,id=run['ids'][0],arm=run['arms'],heat=lvl,window=window,n=len(items),
                 stream=sum(r['stream'] for r in items),foliage=sum(r['foliage'] for r in items),
                 span=st.median(r['span_ms'] for r in items))
        for name in PASSES.values():
            for k in 'vf':
                key=name+'_'+k
                values=[r[key] for r in items if key in r]
                if values:
                    row[key+'_ms']=st.median(values)
                    row[key+'_mean_incl_skips']=sum(values)/len(items)
        summary.append(row)
    return dict(path=str(path),run=run['run'],flight_sha=sha(raw),stage_sha=sha(stages),heat=heat(rows)),frames.values(),summary

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('-o',type=Path,required=True)
    p.add_argument('runs',type=Path,nargs='+')
    a=p.parse_args()
    runs,frames,summary=zip(*(analyze(path) for path in a.runs))
    require(len({r['run'] for r in runs})==len(runs),'repeated run')
    write(a.o,{'runs':runs,'frames':[r for block in frames for r in block],'windows':[r for block in summary for r in block]})
    for block in summary:
        for r in block:
            if r['window']=='all':
                print(*(round(r.get(k,0),2) if isinstance(r.get(k),float) else r.get(k,0) for k in
                        'batch id heat n stream foliage span main_v_ms main_f_ms mirror_v_ms mirror_f_ms foliage_f_mean_incl_skips'.split()))
