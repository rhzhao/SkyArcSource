"""Read one frozen 30 Hz transonic leg per CSV. No image/device access."""
import csv, math, sys
from pathlib import Path
paths = list(map(Path,sys.argv[1:])) or sorted(Path('/Volumes/SkyArcStorage/Diagnostics/Materials211/checked_flight').glob('*/*/raw.csv'))
print('run id all30 focus30 peak_pose peak_ms serial pending')
for p in paths:
    with p.open() as f:
        rows=list(csv.DictReader(f))
    for leg in ('14','28','42','56'):
        run=[r for r in rows if r['id']==leg and int(r['ms'])>=0]
        if not run: continue
        if len(run)!=360 or len({tuple(r[k] for k in ('arm','quality','lib','weather','vis','heat')) for r in run})!=1:
            raise ValueError((p,leg,'mixed conditions or incomplete route'))
        times=[]
        for i,r in enumerate(run):
            t=float(r['gpu_ms'])
            if not (math.isfinite(t) and t>0 and int(r['ms'])==round(i*1000/30) and int(r['serial'])==int(run[0]['serial'])+i):
                raise ValueError((p,leg,i))
            times.append(t)
        def slow(lo,hi):
            j=max(range(lo,hi-28),key=lambda i:sum(times[i:i+30]))
            return f'{j}-{j+29}'
        k=max(range(234,274),key=times.__getitem__)
        print('/'.join(p.parts[-3:-1]),leg,slow(0,359),slow(234,273),k,round(times[k],4),run[k]['serial'],run[k]['pending'])
