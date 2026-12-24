"""Predeclared paired-screen gate. Never pool shots or thermal states."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys
from reduce import read,write

def report(paths):
    by=defaultdict(lambda:defaultdict(list))
    for path in paths:
        for r in read(path/'pairs.csv'):
            assert 'delta_fps' in r
            if int(r['valid']):
                by[r['id'],r['heat']][r['arm']].append(r)
    result=[]
    for (i,h),arms in sorted(by.items()):
        for x,rows in sorted(arms.items()):
            if x=='A': continue
            control=arms.get('A',[])
            entry=dict(id=i,heat=h,arm=x,controls=len(control),pairs=len(rows),
                       orders=' '.join(r['order'] for r in rows))
            passed=len(control)>=3 and len(rows)>=3 and len(set(r['order'] for r in rows))>=2
            for metric,sign in [('fps',1),('p95',-1),('worst',1)]:
                key='delta_'+metric
                noise=max((abs(float(r[key])) for r in control),default=float('nan'))
                changes=[sign*float(r[key]) for r in rows]
                valid=min(changes)>0 and median(changes)>noise if metric=='fps' else median(changes)>=-noise
                passed &= valid
                entry['A_'+metric]=median(float(r['A_'+metric]) for r in rows)
                entry['X_'+metric]=median(float(r['X_'+metric]) for r in rows)
                entry[metric+'_gain']=median(changes)
                entry[metric+'_noise']=noise
                entry[metric+'_min_gain']=min(changes)
            entry['pass_screen']=int(passed)
            result.append(entry)
    return result

if __name__=='__main__':
    dest,*paths=map(Path,sys.argv[1:])
    assert len(paths)==len(set(p.resolve() for p in paths)) and paths
    result=report(paths)
    write(dest,result)
    for r in result:
        print(*(round(x,3) if isinstance(x,float) else x for x in r.values()))
