"""Offline cross-check of frozen 217 Nora traces, immutable CSV inputs only."""
from pathlib import Path
from bisect import bisect_right
from decimal import Decimal
from hashlib import sha256
from math import dist, isfinite
import csv,json,struct
D=Path(__file__).resolve().parents[2]
P=D/'phone217'
def parse(path):
    with path.open() as f: return list(csv.DictReader(f))
def hashes(path):
    return {s.split('  ',1)[1]:s.split('  ',1)[0] for s in path.read_text().splitlines()}
def digest(path):
    return sha256(path.read_bytes()).hexdigest()
def point(row,prefix=''):
    return tuple(float(row[prefix+axis]) for axis in 'xyz')
def delta(a,b,prefix=''):
    return dist(point(a,prefix),point(b,prefix))
def fp32(x):
    return struct.unpack('f',struct.pack('f',x))[0]
def slow(times,step):
    return [(bisect_right(times,t+step)-1-i,i) for i,t in enumerate(times) if t+step<=times[-1]]
out={}
old,new=hashes(D/'A1.sha256'),hashes(D/'stock/A1.sha256')
assert len(old)==7 and old.keys()==new.keys()
out['changed_libs']=sorted(k for k in old if old[k]!=new[k])
out['same_libs']=sorted(k for k in old if old[k]==new[k])
files=hashes(P/'src.sha256')
inputs=['graphics/src/apple/'+x+'.rs' for x in ('route/nora','trial','frame','scene','trace','mod','route')]+['graphics/external_aircraft.rs','crates/sky-aero/src/propulsion.rs','platform/Apple/duo-nora.py']
out['stock_compare']={p:digest(P/'src217'/p)==files[p]==digest(D/'stock/frozen'/p) for p in inputs}
fit=parse(D/'nora/fit3.csv')
oldpath=D/'nora/A-1-1-photo-fit2'
previous=parse(oldpath/'raw.csv')
assert json.loads((oldpath/'run.json').read_text())['route']==digest(D/'lab/graphics/src/apple/route/nora.rs')
assert len(fit)==2761 and len(previous)==690
out['nora_versions']={str(p.relative_to(D)):digest(p) for p in (D/'lab/graphics/src/apple/route/nora.rs',P/'src217/graphics/src/apple/route/nora.rs',D/'nora/fit3.csv')}
for name in ['mac-p1','mac-s1','mac-r1']:
    folder=P/name/'data'
    flight=parse(folder/'flight.csv')
    trace=parse(folder/'nora.csv')
    assert len(flight)==len(trace)
    assert all(a['t']==b['t'] and a['id']==b['id'] and int(b['serial'])==i for i,(a,b) in enumerate(zip(flight,trace),1))
    rows=[{**a,**b} for a,b in zip(flight,trace)]
    ref=[fit[round((float(r['t'])+2)*120)] for r in rows]
    data=out[name]={'count':len(rows),'aircraft':sorted({r['aircraft'] for r in rows}),'flight_sha256': digest(folder/'flight.csv'),'trace_sha256':digest(folder/'nora.csv')}
    data['max_plane_delta_m']=max(delta(a,b) for a,b in zip(rows,ref))
    data['max_camera_delta_m']=max(delta(a,b,'c') for a,b in zip(rows,ref))
    data['bad_gpu']=sum(not (0<float(r['gpu_start_s'])<float(r['gpu_end_s'])<float('inf')) for r in rows)
    lead=[r for r in rows if float(r['t'])<0]
    normal=rows[len(lead):]
    data['bad_present_lead']=sum(not (0<float(r['present_s'])<float('inf')) for r in lead)
    data['bad_present_official']=sum(not (0<float(r['present_s'])<float('inf')) for r in normal)
    data['marker_mismatch_by_time']=[(r['serial'],r['t'],r['id']) for r in rows if int(r['id'])!=1+sum(float(r['t'])>=t for t in (6.9,11.55,15.55))]
    if name=='mac-p1':
        data['old_to_new_shot_deltas']=[dict(id=rows[j+60]['id'],t_old=previous[i+60]['t'],t_new=rows[j+60]['t'],plane_m=delta(previous[i+60],rows[j+60]),camera_m=delta(previous[i+60],rows[j+60],'c')) for i,j in zip((150,264,429,492),(150,264,429,504))]
    if name=='mac-r1':
        stamps=[r['present_s'] for r in normal]
        intervals=slow([float(t) for t in stamps],1)
        exact=slow([int(Decimal(t)*10**8) for t in stamps],10**8)
        data['official_frames']=len(normal)
        data['second_windows']=len(exact)
        data['float_disagreements']=sum(a!=b for a,b in zip(intervals,exact))+abs(len(intervals)-len(exact))
        data['worst_exact_1s_count_start']=min(exact)
out['t_6_9_times_60_f32']={'fixed':fp32(fp32(fp32(267/30)-2)*60),'lab':fp32(fp32(207/30)*60),'threshold':414}
print(json.dumps(out,indent=2))
