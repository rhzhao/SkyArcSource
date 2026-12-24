"""Offline verification of the portable Nora archive. Run with Python 3.9+."""
import csv, hashlib, json, runpy, sys
from pathlib import Path
sys.dont_write_bytecode=True
R=Path(__file__).resolve().parent
def check(ok,why):
    if not ok: raise ValueError(why)
def files(p):
    with p.open(encoding='utf-8') as h:return list(csv.DictReader(h))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sums=R/'SHA256SUMS'
check(sums.is_file() and not sums.is_symlink(),'missing file manifest')
names=set()
for line in sums.read_text().splitlines():
    h,name=line.split('  ',1)
    path=R/name
    check(name not in names and R in path.resolve().parents and path.resolve()==path and digest(path)==h,name)
    names.add(name)
actual={p.relative_to(R).as_posix() for p in R.rglob('*') if p.is_file() and p!=sums and p.name!='.DS_Store' and '__pycache__' not in p.parts}
check(names==actual, 'inventory mismatch '+str(actual^names))
check({'Report.md','Mac/Reflection.json','Stages/report.md','Audit/verified/windows.csv'}<=names,'missing reviews')
sys.path.insert(0,str(R/'Audit'))
import inspect217 as audit
audit.ROUTE=R/'Track/nora.rs'
audit.PATH,audit.PAN=audit.inputs()
validate=runpy.run_path(str(R/'Track/duo-nora.py'))['validate']
meta=files(R/'Trace.csv')
fl=files(R/'Flights.csv')
flights={v['folder']:v for v in fl}
check(len(meta)==len({x['source'] for x in meta})==12,'expected 12 independent captures')
check(len(fl)==len(flights)==8,'expected 8 real-time flights')
check({x['folder'] for x in meta}=={p+'/'+f for p in ('Dusk','Day') for f in ('Anchors','Stages','Flight1','Flight2','Flight3','Flight4')},'missing trace')
frames=lead=missing=0
for item in meta:
    source=R/item['folder']
    for key,rel in (('log','launch.log'),('flight','data/flight.csv'),('nora','data/nora.csv')):
        check(digest(source/rel)==item[key+'_sha'],item['folder']+' '+key)
    expected=json.loads((source/'metrics.json').read_text())
    check(expected['build']==217 and json.loads(json.dumps(validate(source)))==expected,item['folder'])
    if item['mode']=='nora':
        data={n:(source/n).read_bytes() for n in audit.SOURCES}
        result=audit.analyze(data,item['source'])
        check(not result['runs'][0]['diff'],item['source'])
        summary=flights.pop(item['folder'])
        stat=expected['all']; worst=stat['worst_second']
        f=files(source/'data/flight.csv')
        heat='>'.join(r['thermal'] for j,r in enumerate(f) if float(r['t'])>=0 and (j==0 or float(f[j-1]['t'])<0 or f[j-1]['thermal']!=r['thermal']))
        for key,val in dict(source=item['source'],thermal=heat,**{k:stat[k] for k in ('frames','fps','p95_ms','p99_ms','longest_ms','uploads','charged_bytes','streaming_frames','planar_frames','encoder95_ms')},worst=worst['frames'],start_t=worst['start_t'],id_from=worst['start_id'],id_to=worst['end_id'],**{k:expected[k] for k in ('lead_frames','lead_uploads','lead_missing')}).items():
            check(str(val)==summary[key],item['folder']+' '+key)
        frames+=stat['frames'];lead+=expected['lead_frames'];missing+=expected['lead_missing']
anchors=files(R/'Track/anchors.csv')
check([r['png'] for r in anchors]==[f'{p}/{i:02}.png' for p in ['Dusk','Day'] for i in range(1,5)],'anchor order')
for row in anchors:
    check(row['png']==row['period']+'/'+row['id']+'.png','wrong image order')
    check(digest(R/row['png'])==row['sha256']==digest(R/row['period']/'Anchors/data'/Path(row['png']).name),row['png'])
check(not flights and (frames,lead,missing)==(5946,694,26),'incomplete telemetry')
check([v['id_to'] for v in sorted(fl,key=lambda v:v['source'])]==['02']*4+['03']*4,'window locations')
check(min(int(v['worst']) for v in fl)==23 and '**23 帧**' in (R/'Report.md').read_text(),'worst second')
print('OK',len(names),'file digests, 12 captures, 8 real-time flights, 5946 frames, 8 numbered images')
