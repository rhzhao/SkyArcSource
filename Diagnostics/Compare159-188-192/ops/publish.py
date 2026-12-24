"""Make the local analysis portable without putting signing material or console logs in the deliverable."""
from pathlib import Path
import os,json,csv,re,hashlib,itertools,collections
d=Path(os.environ['D']);out=Path(os.environ['DEL']);tables=out/'data'
def read(name):
    with (tables/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def save(name,rows):
    with (tables/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def checksum(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def link(src,dest):
    assert src.is_file(),src
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():assert checksum(src)==checksum(dest),dest
    else:os.link(src,dest)
    return str(dest.relative_to(out)),checksum(src)
def cpu_times(txt):
    stages=[]
    for lab in ['daylight D','night N','night town']:
        m=re.search(r'SkyArc '+lab+r' ready in ([0-9.]+)(ms|s|µs)(?: \(\+(\d+) bytes\))?',txt)
        stages.extend([round(float(m[1])*{'ms':1.,'s':1000.,'µs':.001}[m[2]],4) if m else '',m[3] or '' if m else ''])
    return stages
raw=[];builds=[];rows=[]
for n in [193,194,195]:
    p=d/'packages'/f'install{n}'/'verified.json'
    if not p.is_file():continue
    ob=json.loads(p.read_text())
    builds.append({k:ob[k] for k in ('source_build','install_build','before','after','started','finished','sha256')})
if builds:save('installs',builds)
for name in ('runs','matched-runs','closing-runs'):
    if not (tables/(name+'.csv')).exists():continue
    run=read(name)
    for r in run:
        target=out/'telemetry'/r['build']/r['mode']/r['run']/r['capture']
        folder=Path(r['raw']).parent
        for f in sorted(folder.glob('*.csv')):
            rel,h=link(f,target/f.name)
            raw.append(dict(build=r['build'],mode=r['mode'],run=r['run'],capture=r['capture'],filename=f.name,path=rel,sha256=h))
        if r['capture']=='timing':
            trace=(folder.parent/'launch.log').read_text(errors='replace')
            screen=re.search(r'([0-9]+) city pages, ([0-9]+) city triangles, ([0-9]+) land triangles, ([.0-9]+)s build',trace)
            num=re.search(r'Metal hardware RT • (\d+) triangles',trace)
            D,db,N,nb,T,tb=cpu_times(trace)
            if r['build']!='159':assert num and int(num[1])==4947196 and screen
            rows.append(dict(build=r['build'],mode=r['mode'],run=r['run'],city_pages=screen[1] if screen else '',city_triangles=screen[2] if screen else '',land_triangles=screen[3] if screen else '',rt_triangles=num[1] if num else '',scene_s=screen[4] if screen else '',D_ready_ms=D,D_bytes=db,N_ready_ms=N,N_bytes=nb,night_town_ready_ms=T,night_town_bytes=tb,first_thermal=r['min_heat'],max_thermal=r['max_heat']))
recorded={r['path'] for r in raw}
for meta in sorted((d/'raw').glob('*/*/*/*/valid.json')):
    v,m,lab,kind=meta.relative_to(d/'raw').parts[:-1]
    custom=meta.parent/'data'
    assert checksum(custom/'flight.csv')==json.loads(meta.read_text())['sha256']
    for f in sorted(custom.rglob('*.csv')):
        dest=out/'telemetry'/v/m/lab/kind/f.relative_to(custom)
        if str(dest.relative_to(out)) in recorded: continue
        rel,h=link(f,dest)
        raw.append(dict(build=v,mode=m,run=lab,capture=kind,filename=str(f.relative_to(custom)),path=rel,sha256=h))
save('telemetry-index',raw)
if rows:save('setup',rows)
print(len(builds),'verified installs;',len(raw),'telemetry files;',len(rows),'timed runs')
