from pathlib import Path
import csv,os,json
import numpy as np
B=Path(os.environ['DEL'])
from statistics import median
import itertools
def read(file):
 with file.open() as f:return list(csv.DictReader(f))
def save(name,rows):
 with (B/'data'/name).open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def totals():
 window=[]
 for tag in ['runs','matched-runs','closing-runs']:
    f=B/'data'/(tag+'.csv')
    if not f.exists():continue
    for run in read(f):
        if run['capture']!='timing':continue
        rows=read(Path(run['raw']))
        for scope in ['session','measured']:
            pts=rows if scope=='session' else [r for r in rows if float(r['t'])>=0]
            shown=[float(r['present_s']) for r in pts if float(r['present_s'])>0];assert np.all(np.diff(shown)>0)
            series=[(r['id'],np.array([float(x['present_s']) for x in g if float(x['present_s'])>0])) for i,gr in itertools.groupby(pts,key=lambda r:r['id']) for g in [list(gr)] for r in [g[0]]]
            valid=[(i,p) for i,p in series if len(p)>=2]
            seconds=sum(p[-1]-p[0] for _,p in valid)
            total=sum(len(p)-1 for _,p in valid)
            heat=[int(r['thermal']) for r in pts]
            bad_gpu=sum(not(0<float(r['gpu_start_s'])<float(r['gpu_end_s'])) for r in pts)
            window.append(dict(build=run['build'],mode=run['mode'],run=run['run'],scope=scope,rows=len(pts),segments=len(valid),
                    missing_present=len(pts)-len(shown),bad_gpu=bad_gpu,heat0=heat.count(0),heat1=heat.count(1),heat2=heat.count(2),
                    heat3=heat.count(3),skips=sum(int(r['skips']) for r in pts),span_s=round(shown[-1]-shown[0],5),within_s=round(seconds,5),
                    across_s=round(shown[-1]-shown[0]-seconds,5),fps=round(total/seconds,4)))
 save('timing-qc.csv',window)
if __name__=='__main__':totals()
