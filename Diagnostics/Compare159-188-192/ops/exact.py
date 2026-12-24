"""Round only at presentation. This is a second independent interval check for all report groups."""
from equal import *
from decimal import Decimal,ROUND_HALF_UP
from collections import defaultdict
import bisect
def exact():
 rows=[]
 for lab in ('','closing-'):
    path=B/f'data/{lab}runs.csv'
    if not path.exists():continue
    for run in read(path):
        if run['capture']!='timing':continue
        source=Path(run['raw'])
        assert run['hash']==hashlib.sha256(source.read_bytes()).hexdigest()
        by=defaultdict(list)
        for x in read(source):
            if Decimal(x['t'])>=0:by[x['id']].append(int(Decimal(x['present_s'])*100000000))
        assert list(by)==ids
        for key,shots in list(banks())[:7]:
            observed=[];windows=[]
            for i in shots:
                a=by[i]
                assert a[0]>0 and len(a)>1
                observed.extend(b-a for a,b in zip(a,a[1:]))
                j=0
                for n,t in enumerate(a):
                    if t+100000000>a[-1]:break
                    while j<len(a) and a[j]<=t+100000000:j+=1
                    windows.append((j-n-1,i))
            assert min(observed)>0
            ordered=sorted(observed)
            denom=sum(observed)
            number=len(ordered)
            frame_rate=Decimal(number)*100000000/denom
            near=lambda k:ordered[(k*number+99)//100-1]/100000.
            d=dict(build=run['build'],mode=run['mode'],run='closing' if lab=='closing-' else run['run'],source_run=run['run'],subset=key,n=len(shots),intervals=number,seconds=denom/100000000,fps_exact=str(frame_rate.quantize(Decimal('0.00000001'))),fps_display=str(frame_rate.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)),worst=min(windows)[0],p95=near(95),p99=near(99))
            ref,=[r for r in read(B/'data/table.csv') if all(r[k]==d[k] for k in ('build','mode','run','subset'))]
            assert abs(float(ref['fps'])-float(frame_rate))<=0.00051
            assert abs(float(ref['p95'])-d['p95'])<.00051 and abs(float(ref['p99'])-d['p99'])<.00051
            assert int(ref['worst_1s'])==d['worst']
            rows.append(d)
 save('exact',rows)
 if '--final' in sys.argv:assert len(rows)==56
 print('independent verification of FPS, P95, P99, rolling 1 s completed',len(rows))
if __name__=='__main__':exact()
