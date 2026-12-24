import csv,statistics as st
from pathlib import Path
exec(open('/Volumes/SkyArcStorage/Temp/Review1221/S7/fva.py').read().split('rows=[]')[0])
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs')
for d in sorted(B.glob('*')):
    if d.name.startswith(('five','six')):
        m=metrics(d/'data'); print(d.name, {k:(round(v,3) if isinstance(v,float) else v) for k,v in m.items() if k in ('fps1','town_fps','town_gpu','slow1','town_up','heat')})
for d in ['01-f','02-f']:
    r=list(csv.DictReader(open(f'/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/runs/{d}/data/route218.csv')))
    print(d, r[0]['actual'], r[0]['library_sha256'][:12], r[0]['library'])
    fl=list(csv.DictReader(open(f'/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/runs/{d}/data/flight.csv')))
    for lo,hi in [(1,4),(7.37,9.6),(16.3,17.3),(19,21)]:
        a=[x for x in fl if lo<=float(x['t'])<hi]
        print('  ',lo,hi,round(st.median((float(x['gpu_end_s'])-float(x['gpu_start_s']))*1000 for x in a),2),sorted({x['thermal'] for x in a}))
