"""Check 368's material-branch comparison by route, never by row order.
The inputs are three independent levels of the same eight runs, not three trials.
No frame contents or device data are emitted.
"""
import json
from collections import defaultdict
from math import sqrt, ceil
from statistics import mean
from receipt_check import A, D, raw, rows, t
from check_windows import validate

def comparison():
    by_tag = {}
    for p in ('p-class368r.jsonl','p-class368b.jsonl'):
        for line in (D/'records'/p).read_text().splitlines():
            r=json.loads(line)
            k=r['meta']['tag']
            assert k not in by_tag
            by_tag[k]=r
    assert len(by_tag)==8
    groups=defaultdict(list)
    records=rows(A/'368材质选择-逐趟实显.csv')
    for x in records:
        if x['window']!='focus3s':continue
        k=x['tag']
        origin=by_tag.pop(k)
        y=origin['windows']['focus3s']
        route,arm=x['route'],x['arm']
        assert origin['issued']['arm']==arm==y['arm'] and route==y['route']
        assert x['eligible']==str(y['eligible'])=='1'
        a,b=(float(x[key]) for key in ('source_from_s','source_until_s'))
        assert (a,b)=={'bridge':(165.7,168.7),'ridge':(38.9,41.9)}[route]
        v=[z for z in raw('368-'+k).values() if a<=float(z['sim_s'])<b]
        validate(v)
        assert len(v)==int(x['n'])==int(y['n'])==int(x['direct_n'])+1
        assert all(z['thermal']=='1' and z['planar']=='1' and z['clock']=='0' for z in v)
        stamps=[t(z,'present') for z in v]
        intervals=[j-i for i,j in zip(stamps,stamps[1:])]
        fps=1000*len(intervals)/sum(intervals)
        adj=sqrt(mean((j-i)**2 for i,j in zip(intervals,intervals[1:])))
        p99=sorted(intervals)[ceil(.99*len(intervals))-1]
        for key,val in [('fps',fps),('adj_rms_ms',adj),('p99_ms',p99)]:
            assert abs(val-float(x[key]))<.000501 and float(x[key])==float(y[key]),(k,key,val,x[key],y[key])
        assert float(x['worst_1s'])==float(y['worst_1s'])
        groups[route,arm].append((fps,adj,p99,float(x['worst_1s'])))
        print(k,route,arm,len(intervals),f'{fps:.4f}',f'{adj:.5f}',f'{p99:.3f}',x['worst_1s'])
    assert not by_tag and len(groups)==4
    print('equal weight per flight: route, arm, fps, adjacent RMS ms, p99 ms, archival worst second')
    for route in ('ridge','bridge'):
        for arm in ('town','sun'):
            seq=groups[route,arm]
            assert len(seq)==2
            print(route,arm,*[f'{mean(vals):.5f}' for vals in zip(*seq)])

if __name__=='__main__': comparison()
