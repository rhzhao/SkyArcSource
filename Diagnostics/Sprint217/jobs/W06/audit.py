"""Inventory only, never combine timing and streaming without capture keys."""
from pathlib import Path
import csv, collections, json, sys, subprocess, hashlib, runpy
here=Path(__file__).resolve().parent
D=here.parents[1]
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
def rows(p): return list(csv.DictReader(p.open()))
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
src=D/'frozen/graphics/src/apple/geometry.rs'
mod=runpy.run_path(str(K/'STREAM/patch.py'))
print('216 geometry',digest(src),'patch',digest(K/'STREAM/patch.py'),'anchors',len(mod['EDITS']),'in-memory transform chars',len(mod['transform'](src.read_text())))
for p in sorted((D/'phone216').glob('*/data/flight.csv')):
    a=rows(p)
    b=[r for r in a if r['id']=='28']
    w=[r for r in b if 7.8<=float(r['t'])<=9.1]
    print(p.relative_to(D),'sha256',digest(p),'all',len(a),'quality/RT/fx/width/height/weather',sorted(set(tuple(r[k] for k in ('quality','rt','fx','w','h','weather')) for r in a)))
    print('rows28',len(b),'window28',len(w),'streaming1_in_window',sum(int(r['streaming']) for r in w),'skipsTotal',sum(int(r['skips']) for r in a),'duplicates(id,t)',len(a)-len(set((r['id'],r['t']) for r in a)),'serialKey',('serial' in a[0]),'streamFile',(p.parent/'stream.csv').is_file())
    s=p.parent/'stages.csv'
    if s.exists():
        v=rows(s)
        print('28 repeats',sorted(set(r['repeat'] for r in v if r['id']=='28')),'28 flight t',sorted(set(r['t'] for r in b)))
m=D/'run/Checked-motion-2-base'
a=rows(m/'raw.csv')
b=[r for r in a if r['id']=='28']
print('motion',digest(m/'raw.csv'),'rows',len(a),'serial','continuous' if [int(r['serial']) for r in a]==list(range(1,len(a)+1)) else 'gap','28',len(b),'bounds',b[0]['serial'],b[-1]['serial'],'pending',collections.Counter(r['pending'] for r in b),'frame',collections.Counter(r['frame'] for r in b),'streamFile',(m/'stream.csv').is_file())
print('28 exact grid + ABBA',[(r['ms'],r['arm'],r['slot'],r['weather'],r['vis'],r['lib'],r['quality']) for r in b]==[(str(round(t*1000/30)),arm,str(slot),'0','0','hardware','2') for t in range(234,274) for slot,arm in enumerate('ABBA')])
n=D/'nora/A-1-1-stages-fit2'
for p in (m,n):
    print(p)
    if not (p/'ok').is_file(): raise ValueError('unfinished capture')
    res=subprocess.run([sys.executable,'-B',str(here/'join.py'),str(p)],capture_output=True,text=True)
    print('return',res.returncode,'stdout bytes',len(res.stdout),'stderr',res.stderr.strip())
    if res.returncode!=1 or res.stdout or 'REJECT' not in res.stderr: raise RuntimeError(p)
for p in ('raw.csv','stream.csv','stages.csv','run.json'):
    f=n/p
    print(p,digest(f),len(rows(f)) if p.endswith('.csv') else '')
b=rows(n/'stream.csv')
print('stream alone',{k:sum(int(r[k]) for r in b) for k in ('uploads','gen_worker','evicted','stale','rejected','upload_failed')})
print('stage alone',collections.Counter(r['stage'] for r in rows(n/'stages.csv')))
