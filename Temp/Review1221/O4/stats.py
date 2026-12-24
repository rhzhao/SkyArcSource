import csv,collections
D='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/maclab/'
import numpy as np,os
runs=['i01','i02','obs1-F','obs2-W','obs3-C','obs4-W','n61-F','n62-N','n63-C','n64-N']
def img(run,s,r):
    p=f'{D}{run}/main/{s}-{r:04d}.bgra'
    return np.fromfile(p,np.uint8).reshape(1081,1536,4).astype(int)
for run in runs:
    rows=list(csv.DictReader(open(D+run+'/observed.csv')))
    by=collections.defaultdict(list)
    for r in rows: by[r['serial']].append(r)
    for s,rs in by.items():
        ims=[img(run,s,int(r['rep'])) for r in rs]
        # majority
        keys=[i.tobytes() for i in ims]; maj=max(set(keys),key=keys.count); m=ims[keys.index(maj)]
        diffs=[int((i!=m).any(2).sum()) for i in ims]
        if any(diffs) : print(run,s,'diff',diffs,'gpu',[round(float(r['gpu_ms']),2) for r in rs],'upl',[r['uploads'] for r in rs])
