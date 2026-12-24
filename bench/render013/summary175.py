"""Combine valid paired FPS deltas, never compare across thermal groups."""
import csv,sys
from pathlib import Path
from statistics import median
from collections import defaultdict

def summarize(root):
    groups=defaultdict(list)
    for file in sorted(root.glob('*/pairs.csv')):
        with file.open() as f:
            for r in csv.DictReader(f):
                if 'delta_fps' in r and r['valid']=='1':
                    groups[r['id'],r['heat'],r['arm']].append(r)
    with (root/'timing.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(('id','thermal','candidate','aa_count','candidate_count','max_aa_abs_fps',
                    'median_fps_delta','median_p95_delta_ms','median_worst_delta','min_fps_delta',
                    'max_fps_delta','fixed_fps_pass'))
        for (shot,heat,arm),rows in sorted(groups.items()):
            if arm=='A': continue
            aa=groups.get((shot,heat,'A'),[])
            noise=max((abs(float(r['delta_fps'])) for r in aa),default=float('nan'))
            gains=[float(r['delta_fps']) for r in rows]
            passed=min(len(rows),len(aa))>=3 and min(gains)>0 and median(gains)>noise
            w.writerow([shot,heat,arm,len(aa),len(rows),noise,median(gains),
                        median(float(r['delta_p95']) for r in rows),
                        median(float(r['delta_worst']) for r in rows),min(gains),max(gains),int(passed)])

if __name__=='__main__':summarize(Path(sys.argv[1]))
