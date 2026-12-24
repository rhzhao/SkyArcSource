import csv,statistics as st
from pathlib import Path
exec(open('/Volumes/SkyArcStorage/Temp/Review1221/S7/fva.py').read().split('rows=[]')[0])
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs')
import glob
for grp in ['four1','six2']:
    ds=sorted(B.glob(grp+'-*'))
    res={}
    for d in ds:
        arm=d.name.split('-')[-1]; res.setdefault(arm,[]).append(metrics(d/'data'))
    for k in ['fps1','town_fps','town_gpu','p99_1','slow1','town_up','heat']:
        print(grp,k,{a:([x[k] for x in v] if k in('town_up','heat') else round(st.fmean(x[k] for x in v),3)) for a,v in res.items()})
print([d.name for d in B.iterdir()])
