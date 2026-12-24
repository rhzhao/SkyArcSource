"""ON5: per-rep (block) B-A medians of gpu_ms for q2 time runs; arm A=base(control), B=sources."""
import csv,json,statistics as st,sys
from pathlib import Path
R=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/run')
for name in sys.argv[1:]:
    r=R/name
    if not (r/'ok').exists(): print(name,'NOT OK');continue
    rows=list(csv.DictReader(open(r/'raw.csv')))
    for i in sorted({x['id'] for x in rows}):
        out=[]
        for rep in sorted({x['rep'] for x in rows}):
            g=lambda a:[float(x['gpu_ms']) for x in rows if x['id']==i and x['rep']==rep and x['arm']==a]
            a,b=g('A'),g('B'); A,Bm=st.median(a),st.median(b)
            out.append(f"r{rep}:{A:.2f}/{Bm:.2f}({(Bm-A):+.2f},{(Bm-A)/A*100:+.1f}%)")
        heat={x['heat'] for x in rows if x['id']==i}; lib={x['lib']+x['quality'] for x in rows if x['id']==i}
        print(f"{name:34s} {i} "+' '.join(out)+f" heat={sorted(heat)} {lib}")
