import csv,statistics as st
from pathlib import Path
exec(open('/Volumes/SkyArcStorage/Temp/Review1221/S7/fva.py').read().split('rows=[]')[0])
for d in sorted(Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/runs').iterdir()):
    dd=d/'data'
    if not (dd/'flight.csv').exists(): print(d.name,'no data'); continue
    try:
        m=metrics(dd); print(d.name, {k:(round(v,3) if isinstance(v,float) else v) for k,v in m.items() if k in ('fps1','town_fps','town_gpu','p99_1','slow1','town_up','heat')})
    except Exception as e: print(d.name,e)
