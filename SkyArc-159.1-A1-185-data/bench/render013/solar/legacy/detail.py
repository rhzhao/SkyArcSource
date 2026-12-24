"""Supplemental, same-device comparisons. Preserve raw differences in coverage and thermal state."""
import csv
import os
from pathlib import Path
from statistics import median
from compare import IDS, PERIODS, rows, intervals, stats, compare, write, load

e=Path(os.environ['E'])
out=e/'comparison'
x=e/'legacy'
p=e/'phone'
def unique(root,pattern):
    path,=root.glob(pattern+'/data')
    return path

def hot():
    files=(unique(x/'hot','city-183-*'),unique(p,'city-185-*'))
    batches=[rows(f/'results.csv') for f in files]
    assert [v['id'] for v in batches[0]]==[v['id'] for v in batches[1]]
    for d in files:
        for r in rows(d/'flight.csv'):
            assert (r['status'],r['thermal'],r['interrupted'],r['rt'],r['quality'],r['fx'])==('4','2','0','1','1','1')
            assert tuple(r[k] for k in ('w','h','out_w','out_h'))==('1536','1081','2853','2007')
    def select(r):
        return {k:float(r[k]) for k in ('fps','worst_1s','p95','longest','thermal_min','thermal_max','peak_mib','streaming_pct','encode_p95','drawable_p95')}
    write(out/'hot.csv',[compare(select(a),select(b),id=a['id'],period=a['period'],scene=a['scene']) for a,b in zip(*batches)])

def windows():
    traces=[intervals(load(d,'timing')) for d in (unique(x/'phone','timing-183-*'),unique(p,'timing-185-*'))]
    details=[]
    for idx in IDS:
        a,b=([k for k in t if k[0]['id']==idx] for t in traces)
        scene=a[0][0]['scene']
        def worst(v):
            ts=[float(q[0]['present_s']) for q in v]+[float(v[-1][1]['present_s'])]
            from bisect import bisect_right
            n,i=min((bisect_right(ts,t+1)-j-1,j) for j,t in enumerate(ts) if t+1<=ts[-1])
            group=v[i:i+n]
            return dict(start_t=float(v[i][0]['t']),frames=n,
                heat=int(v[i][0]['thermal']),pending=sum(int(q[1]['streaming']) for q in group),
                enc_ms=median(float(q[1]['encode_ms']) for q in group),
                wait_ms=median(float(q[1]['drawable_ms']) for q in group))
        d=dict(id=idx,scene=scene)
        for key,batch in [('legacy',a),('a1',b)]:
            for k,val in worst(batch).items():
                d[key+'_'+k]=round(val,4)
        details.append(d)
    write(out/'windows.csv',details)
    # Transonic windows use the same trajectory clock, not the order of callback receipt.
    pulse=[]
    for idx in IDS[13::14]:
        for start,end in [(0,7),(7,9),(9,12)]:
            pair=[]
            for trace in traces:
                v=[r for r in trace if r[0]['id']==idx and float(r[0]['t'])>=start and float(r[1]['t'])<end]
                assert len(v)>1
                pair.append(stats(v))
            pulse.append(compare(*pair,id=idx,start=start,end=end))
    write(out/'pulse.csv',pulse)

if __name__=='__main__':
    hot()
    if (out/'summary.csv').exists(): windows()
