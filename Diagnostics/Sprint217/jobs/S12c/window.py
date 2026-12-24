"""Read-only 30 Hz pose alignment on historical CSVs. No stage attribution."""
import csv
from pathlib import Path
from statistics import median
base=Path("/Volumes/SkyArcStorage/Diagnostics/Materials211/checked_flight")
arms={"A":[],"B":[]}
for path in sorted(base.glob("*/*/raw.csv")):
    with path.open() as f:
        rows=[r for r in csv.DictReader(f) if r["id"]=="28" and int(r["ms"])>=0]
    arm=path.parent.name[-1]
    assert len(rows)==360
    for i,r in enumerate(rows):
        assert int(r["ms"])==round(i*1000/30)
        assert (r["weather"],r["vis"],r["quality"],r["lib"],r["heat"])==("0","0","2","hardware","0")
    gpu=[float(r["gpu_ms"]) for r in rows]
    arms[arm].append(gpu)
    total,start=max((sum(gpu[i:i+30]),i) for i in range(len(gpu)-29))
    print(path.relative_to(base),start,start+29,round(total,3),sum(r["pending"]=="true" for r in rows[234:274]))
for arm, runs in arms.items():
    assert len(runs)==4
    print(arm, sorted(((round(median(run[i] for run in runs),3),i) for i in range(234,274)), reverse=True)[:5])
