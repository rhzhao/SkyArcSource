import csv,statistics as st,collections,sys
from pathlib import Path
exec(open('/Volumes/SkyArcStorage/Temp/Review1221/S7/fva.py').read().split('rows=[]')[0])
B=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/runs/225')
g=collections.defaultdict(dict)
for d in sorted(B.glob('time*')):
    n=d.name; key,slot=n.rsplit('-',1)
    dd=d/'data' if (d/'data').exists() else d
    if not (dd/'flight.csv').exists(): print('nodata',n); continue
    try: g[key][slot]=metrics(dd)
    except Exception as e: print('ERR',n,e)
for k,v in sorted(g.items()):
    a=[m for s,m in v.items() if s[1]=='A']; b=[m for s,m in v.items() if s[1]=='S']
    heat=''.join(sorted(m['heat'] for m in v.values()))
    if b:
        print(k,len(a),len(b),'heat',heat,' '.join(f"{x}:{st.fmean(m[x] for m in a):.2f}>{st.fmean(m[x] for m in b):.2f}" for x in ['fps1','town_fps','town_gpu','p99_1','slow1']))
    else:
        a1=[m for s,m in v.items() if s[0] in '14'];a2=[m for s,m in v.items() if s[0] in '23']
        print(k,len(v),'heat',heat,'A/A', ' '.join(f"{x}:{(st.fmean(m[x] for m in a2)-st.fmean(m[x] for m in a1)) if a2 and a1 else 0:+.2f}" for x in ['fps1','town_fps','town_gpu','p99_1','slow1']),'mean fps1 %.2f'%st.fmean(m['fps1'] for m in v.values()))
