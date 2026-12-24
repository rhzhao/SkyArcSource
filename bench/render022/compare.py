import csv,sys,statistics as st
from collections import defaultdict
from pathlib import Path
t=Path(sys.argv[1])
med=st.median
with (t/'pairs.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['run','id','pair','rep','base_ms','test_ms','gain_ms','max_drift','heat','valid'])
 for n in sys.argv[2:]:
    group=defaultdict(list)
    for row in csv.DictReader((t/n/'raw.csv').open()):
        group[row['id'],row['pair'],int(row['rep'])].append(row)
    assert len(group)==6*3*4
    for (i,p,r),a in sorted(group.items()):
        assert [(int(v['slot']),int(v['frame'])) for v in a]==[(j,k) for j in range(4) for k in range(3,15)]
        assert ''.join(v['variant'] for v in a[::12])==(''.join([p,p[::-1]]) if r%2==0 else p[::-1]+p)
        m=[med(float(v['gpu_ms']) for v in a[j:j+12]) for j in range(0,48,12)]
        h=set(x['thermal'] for x in a)
        o,b=m[::3],m[1:3]
        drift=max(abs(x-y)/med([x,y]) for x,y in (o,b))
        x,y=(med(o),med(b)) if r%2==0 else (med(b),med(o))
        w.writerow([n,i,p,r,x,y,x-y,drift,'/'.join(sorted(h)),int(drift<=.1 and len(h)==1)])
a=list(csv.DictReader((t/'pairs.csv').open()))
for i in sorted(set(v['id'] for v in a)):
 for p in ['AA','AB','AC']:
    g=[v for v in a if v['id']==i and v['pair']==p and v['valid']=='1']
    gain=[float(v['gain_ms']) for v in g]
    print(i,p,len(g),*[round(k,3) for k in ([med(gain),max(map(abs,gain)),med(float(v['base_ms']) for v in g)] if g else [])])
