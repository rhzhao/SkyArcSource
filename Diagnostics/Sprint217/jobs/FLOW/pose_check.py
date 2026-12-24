#!/usr/bin/env python3
"""Offline Sprint217 coverage check. No timed measurements, device or render access."""
import csv, hashlib, json, math, sys
from collections import defaultdict
from decimal import Decimal as Dec
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parents[1]
MOTION = D/'run/Checked-motion-2-base'
SOURCE = D/'frozen/graphics/src'
TICKS = tuple(range(234*4, 273*4+1, 4))
GATE = {'quality':'1','w':'1536','h':'1081','out_w':'2853','out_h':'2007',
        'rt':'1','fx':'1','status':'4','weather':'0','mist_test':'0',
        'interrupted':'0','full_mirror':'0','low_power':'0'}
def check(condition, what):
    if not condition:
        raise ValueError(what)
def save(file, rows):
    with (HERE/file).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def read(path):
    with path.open(encoding='utf-8') as f:
        yield from csv.DictReader(f)
def seconds(s):
    v=Dec(s)*100000000
    check(v.is_finite() and v>0 and int(v)==v, 'invalid 10 ns stamp')
    return int(v)
def overlap(pairs):
    # Span of command intervals only. Never interpret this as utilization.
    events=defaultdict(int)
    for a,b in pairs:
        check(0<a<b,'malformed GPU interval')
        events[a]+=1
        events[b]-=1
    prev=min(events)
    depth=high=union=multi=0
    for tick,change in sorted(events.items()):
        if depth>=1: union+=tick-prev
        if depth>=2: multi+=tick-prev
        prev=tick
        depth+=change
        high=max(high,depth)
    adjacent=sum(max(a,c)<min(b,d) for (a,b),(c,d) in zip(pairs,pairs[1:]))
    return adjacent,high,union,multi
def route_tick(r):
    # route.rs:13th zero-based leg t in (1,11): v=180+t*20. speed rounded to 0.001 m/s.
    t=float(r['t'])
    tick=round(6*(float(r['speed'])-180))
    u=tick/120
    check(1<u<11 and abs(t-u)<1/240+0.000007, 'trajectory clock mismatch')
    check(abs(float(r['speed'])-(180+tick/6))<.00055,'speed mismatch')
    check(abs(float(r['x'])-1850)<.001 and abs(float(r['y'])-690)<.001 and
          abs(float(r['z'])-(1390-200*u-10*(u-1)**2))<.0015, 'position mismatch')
    return tick
def grid(rows):
    key={round(k*1000/120):k for k in TICKS}
    check(len(rows)==4*len(key), 'motion count mismatch')
    # Validate in file order so a repeated or missing pose cannot create a second alignment.
    for j,r in enumerate(rows):
        check(key[int(r['ms'])]==TICKS[j//4] and int(r['slot'])==j%4 and r['arm']=='ABBA'[j%4],
              'motion slot or pose mismatch')
        check(all(r[k]==v for k,v in {'quality':'2','lib':'hardware','weather':'0','vis':'0',
              'rep':'0','frame':'0','pending':'false','skip':'0','sea':str(int(r['arm']=='B'))}.items()),
              'motion cfg mismatch')
        if j: check(int(r['serial'])==int(rows[j-1]['serial'])+1,'motion sequence mismatch')
    return key
def read_q1(path):
    clocks=[]; geo={}
    for i,r in enumerate(read(path/'data/flight.csv'),2):
        if float(r['t'])<0: continue
        check(all(r[k]==v for k,v in GATE.items()),f'changed ledger {path.name} line {i}')
        if r['id'] in ('14','28') and 7.78 <= float(r['t']) <= 9.12:
            k=route_tick(r)
            check(k not in geo,'duplicate physical sample')
            geo[k]=(i,r)
        clocks.append(r)
    return clocks,geo
def run():
    paths=sorted((D/'phone216').glob('timing-216-20261219-*'))
    check(len(paths)==4,'expected four existing phone runs')
    inputs=[MOTION/'raw.csv',MOTION/'inputs.json',SOURCE/'session.rs',SOURCE/'apple/route.rs',
            SOURCE/'apple/trial.rs',SOURCE/'apple/render.rs',SOURCE/'apple/mod.rs',
            D.parents[1]/'Workspace/SkyArcEngine/bench/render030/replay.rs']
    motion=[r for r in read(MOTION/'raw.csv') if r['id']=='28']
    grid(motion)
    overlap_rows=[]; coverage=[]; detail=[]; shared=set(TICKS)
    for path in paths:
        raw=path/'data/flight.csv'
        meta=path/'run.json'
        inputs.extend([raw,meta])
        desc=json.loads(meta.read_text())
        check(desc['build']==216 and desc['mode']=='timing' and desc['run']==path.name,'wrong phone input')
        lines,geo=read_q1(path)
        byid=defaultdict(list)
        for r in lines: byid[r['id']].append(r)
        check(list(byid)==desc['ids'], 'shot list mismatch')
        for shot,rows in byid.items():
            gpu=[(seconds(r['gpu_start_s']),seconds(r['gpu_end_s'])) for r in rows]
            present=[seconds(r['present_s']) for r in rows]
            check(all(a<b for a,b in zip(present,present[1:])), 'present time reversal')
            ad,depth,union,multi=overlap(gpu)
            overlap_rows.append(dict(run=path.name,id=shot,heat='|'.join(sorted({r['thermal'] for r in rows})),
                n=len(rows),pairs=len(rows)-1,overlapping_pairs=ad,max_interval_depth=depth,
                interval_union_ms=f'{union/1e5:.5f}',at_least_two_ms=f'{multi/1e5:.5f}',
                fraction_at_least_two=f'{multi/union:.6f}',
                present_span_ms=f'{(present[-1]-present[0])/1e5:.5f}'))
        shot='28' if '28' in byid else '14'
        exact=set(geo)&set(TICKS)
        if shot=='28': shared &= exact
        covered={k for k in geo if TICKS[0]<=k<=TICKS[-1]}
        coverage.append(dict(run=path.name,id=shot,q1_physics_window=len(covered),q2_corresponding_id=int(shot=='28'),
                             matched_30hz_grid=len(exact),grid_indices=' '.join(str(k//4) for k in sorted(exact))))
        for k in TICKS:
            nearest=min(geo,key=lambda s:abs(float(geo[s][1]['t'])-k/120))
            i,r=geo[nearest]
            detail.append(dict(run=path.name,id=shot,pose=k//4,tick120=k,nearest_line=i,
                t=r['t'],logged_mach=r['mach'],nearest_tick=nearest,tick_offset=nearest-k,
                z=r['z'],target_z=f'{1390-200*k/120-10*(k/120-1)**2:.4f}',
                exact_tick_in_run=int(k in exact),exact_line=geo[k][0] if k in geo else '',
                same_period_q2_present=int(shot=='28'),performance_pair_eligible=0))
    save('intervals.csv',overlap_rows)
    save('coverage.csv',coverage)
    save('nearest.csv',detail)
    save('hashes.csv',[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in inputs])
    print('same ID 28 physical tick intersection on 30 Hz grid:',sorted(k//4 for k in shared))
    print('motion poses, ABBA rows, phone formal rows:',len(TICKS),len(motion),sum(r['n'] for r in overlap_rows))
    print('no cross-platform performance pairs')
def test():
    check(overlap([(1,6),(2,4),(3,7),(9,11)])==(2,3,8,4),'overlap unit test')
    check(overlap([(1,2),(2,3)])==(0,1,2,0),'touching intervals')
    r=dict(t='7.80104',speed='336.000',x='1850',y='690',z='-632.400')
    check(route_tick(r)==936,'geometry positive case')
    rows=[r for r in read(MOTION/'raw.csv') if r['id']=='28']
    grid(rows)
    for test in (lambda: route_tick(dict(r,z='-632.415')),lambda: route_tick(dict(r,t='7.82')),
                 lambda: grid(rows[:-4]),lambda: grid([rows[1],rows[0]]+rows[2:]),
                 lambda: grid([{**rows[0],'quality':'1'}]+rows[1:]),lambda: seconds('0.0000'),
                 lambda: overlap([(1,1)])):
        try:test()
        except ValueError:continue
        raise RuntimeError('bad input passed')
    print('positive checks 4, malformed inputs rejected 7')
if __name__=='__main__':
    test()
    if '--test' not in sys.argv:run()
