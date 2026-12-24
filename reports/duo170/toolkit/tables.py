"""Print comparison tables with full-run denominators."""
from pathlib import Path
import csv
R=Path(__file__).resolve().parents[1]
def load(path):
    with path.open() as f:return list(csv.DictReader(f))
rows=load(R/'summary.csv')
runs=['169a','169b','full170','full171','full172','full172b']
for run in runs:
    stats={r['group']:r for r in rows if r['run']==run and r['period']=='合计'}
    if not stats:continue
    group=stats['城市八段']
    pulse=stats['M 0.95–1.05']
    count=int(pulse['frames'])-4
    print('|',run,'|',*[f"{float(v['fps']):.2f} / {v['worst_1s']} / {float(v['p95']):.1f} |" for v in (group,pulse)],pulse['over67ms'],'/',count,'|',stats['全航线']['fps'],'|')
for r in rows:
    if r['run']=='full172b' and r['group'] in ['城市八段','M 0.95–1.05','加速全段']:
        print(*(r[k] for k in ['group','period','fps','worst_1s','p95','over67ms','hud_p95','encode_p95','drawable_p95','peak_mib']))
