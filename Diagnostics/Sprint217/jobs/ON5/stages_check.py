"""ON5 read-only: physical-arm stage deltas for ok stock stages runs (q2 hardware)."""
import csv,json,statistics as st,sys
from pathlib import Path
import os;R=Path(os.environ.get('RUNDIR','/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/run'))
STAGES=['Survey and flight','Planar reflection']
def load(r):
    raw={(int(x['id']),int(x['serial'])):x for x in csv.DictReader(open(r/'raw.csv'))}
    j=json.loads((r/'inputs.json').read_text())
    base=j['base']; out={}
    libs=set(x['lib']+'/q'+x['quality'] for x in raw.values()); heat=set(x['heat'] for x in raw.values())
    for s in csv.DictReader(open(r/'stages.csv')):
        k=(int(s['id']),int(s['repeat'])); x=raw[k]
        # arm A = base (control) ; arm B = sources
        phys = base if x['arm']=='A' else ('BB' if base!='BB' else r.name.split('XvsX')[1].split('-')[0])
        if s['stage'] in STAGES:
            out.setdefault((k[0],s['stage'],phys),[]).append(float(s['f_ms']))
        if s['stage']=='Survey and flight':
            out.setdefault((k[0],'gpu',phys),[]).append(float(x['gpu_ms']))
    return out,libs,heat,base
rows=[]
for r in sorted(R.iterdir()):
    if not (r/'ok').exists() or not (r/'stages.csv').exists(): continue
    out,libs,heat,base=load(r)
    arms=sorted({k[2] for k in out})
    for i in sorted({k[0] for k in out}):
        for stg in STAGES+['gpu']:
            m={a:st.median(out[(i,stg,a)]) for a in arms if (i,stg,a) in out}
            n={a:len(out[(i,stg,a)]) for a in arms if (i,stg,a) in out}
            print(f"{r.name:45s} {i:02d} {stg:18s} "+' '.join(f"{a}={m[a]:.3f}(n{n[a]})" for a in m)+f" libs={libs} heat={heat}")
