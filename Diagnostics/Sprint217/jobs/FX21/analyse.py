#!/usr/bin/env python3
"""Build 217 Nora. Run with /usr/bin/python3 -B analyse.py in jobs/FX21.
Reads Trace.csv, Flights.csv and the eight flights' two frame tables.
All timestamp differences use integer 10 ns ticks. No external modules or subprocesses.
"""
import csv
import hashlib
import itertools
import math
import statistics as st
from bisect import bisect_left
from pathlib import Path

OUT = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/FX21')
ROOT = Path('/Volumes/SkyArcStorage/Deliveries/Sprint217/Nora')
assert Path(__file__).resolve().parent == OUT and OUT.resolve() == OUT
TICKS = 100_000_000
W = {'LakeEntry': (11.60, 12.60), 'W1': (6.18, 7.18), 'W2': (8.60, 9.60), 'W3': (13.12, 14.12),
     'W4': (14.30, 15.30), 'W5': (16.30, 17.30), 'W6': (17.80, 18.80)}
SCENES = ['01', '02', '03', '04']
SCOPES = ['all'] + SCENES + list(W)
def read(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
def write(name, rows):
    keys = dict.fromkeys(k for r in rows for k in r)
    with (OUT/name).open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=keys, lineterminator='\n')
        writer.writeheader()
        for r in rows:
            writer.writerow({k:round(v, 6) if isinstance(v, float) else v for k,v in r.items()})
def q(v, p):
    a = sorted(v)
    i = (len(a)-1)*p
    return a[int(i)] + (a[math.ceil(i)]-a[int(i)])*(i%1)
def vector(rows, key):
    return [r[key] for r in rows]
def seq(rows, key):
    return '>'.join(str(v) for v,_ in itertools.groupby(vector(rows, key)))
def avg(rows, key):
    return st.fmean(vector(rows, key)) if rows else None
def ticks(x):
    a,b = x.split('.')
    assert len(b)==8
    return int(a)*TICKS + int(b)
def ms(delta):
    return delta/100_000
def clipped(arr, lim):
    a,b = lim
    return [r for r in arr if a <= r['t'] < b]
def selection(arr, scope):
    if scope == 'all':
        return arr
    if scope in W:
        return clipped(arr, W[scope])
    return [r for r in arr if r['id']==scope]
def frames(ref, meta):
    folder = ref['folder']
    assert folder==meta['folder'] and meta['source']==ref['source'] and meta['mode']=='nora'
    assert folder in {f'{p}/Flight{i}' for p in ['Day','Dusk'] for i in range(1,5)}
    block = []
    for table in ('flight','nora'):
        p = ROOT/folder/'data'/(table+'.csv')
        assert hashlib.sha256(p.read_bytes()).hexdigest()==meta[table+'_sha']
        block.append(read(p))
    flight,nora = block
    assert len(flight)==len(nora)
    arr = []
    for i,(a,b) in enumerate(zip(flight,nora)):
        assert (a['id'],a['t'])==(b['id'],b['t']) and int(b['serial'])==i+1
        if float(a['t']) < 0:
            assert i < int(ref['lead_frames'])
            continue
        assert float(a['t'])<21 and i>=int(ref['lead_frames'])
        assert all(int(a[k])==v for k,v in dict(period=int(folder.startswith('Dusk')),status=4,
            w=1536,h=1081,out_w=2853,out_h=2007,low_power=0,skips=0,interrupted=0,
            weather=0,rt=1,fx=1,quality=1,mist_test=0,full_mirror=0).items())
        assert int(b['planar'])==1
        start,end,p = (ticks(a[k]) for k in ['gpu_start_s','gpu_end_s','present_s'])
        assert 0 < start < end < p
        x = dict(serial=i+1,t=float(a['t']),id=a['id'],scene=a['scene'],heat=int(a['thermal']),
                 cpu=float(a['cpu_ms']),encode=float(a['encode_ms']),wait=float(a['drawable_ms']),
                 stream=int(a['streaming']),uploads=int(b['uploads']),charged_bytes=int(b['charged_bytes']),
                 start=start,end=end,p=p,span=ms(end-start),lag=ms(p-end))
        assert bool(x['uploads'])==bool(x['charged_bytes'])
        if arr:
            prev = arr[-1]
            assert x['t']>prev['t'] and start>prev['start'] and end>prev['end'] and p>prev['p']
            assert len(arr)<2 or start>=arr[-2]['end']  # no triple overlap
            x.update(dt=ms(p-prev['p']),end_dt=ms(end-prev['end']),start_dt=ms(start-prev['start']),
                     overlap=ms(max(0,prev['end']-start)),gap=ms(max(0,start-prev['end'])))
        arr.append(x)
    uploads = [float(x['t']) for x in nora if int(x['uploads'])]
    for j,x in enumerate(arr):
        x['quiet'] = all(t<arr[max(0,j-1)]['t']-.1000001 or t>x['t']+.1000001 for t in uploads)
        x['isolated'] = not any(y['uploads'] for y in arr[max(0,j-1):j+2])
    assert len(arr)==int(ref['frames']) and seq(arr,'heat')==ref['thermal']
    assert seq(arr,'id')=='01>02>03>04'
    assert len(flight)-len(arr)==int(ref['lead_frames'])
    assert sum(float(x['present_s'])<=0 for x in flight if float(x['t'])<0)==int(ref['lead_missing'])
    assert len(arr)==int(ref['planar_frames'])
    assert sum(int(j['uploads']) for j in nora[:int(ref['lead_frames'])])==int(ref['lead_uploads'])
    for k,h in [('uploads','uploads'),('charged_bytes','charged_bytes'),('stream','streaming_frames')]:
        assert sum(vector(arr,k))==int(ref[h])
    return arr

def measure(a):
    pairs = [x for v,x in zip(a,a[1:]) if v['serial']+1==x['serial']]
    result = dict(frames=len(a),n=len(pairs),uploads=sum(vector(a,'uploads')),
                  upload_frames=sum(x['uploads']>0 for x in a),charged_bytes=sum(vector(a,'charged_bytes')),
                  streaming=sum(vector(a,'stream')))
    for k in ['cpu','encode','wait','span','lag','dt','end_dt','start_dt','overlap','gap']:
        values = vector(a if k in ['cpu','encode','wait','span','lag'] else pairs,k)
        if values:
            result.update({k:st.fmean(values), k+'_p50':q(values,.50), k+'_p95':q(values,.95),
                           k+'_p99':q(values,.99), k+'_max':max(values)})
    if not pairs:
        return result
    pos = [x for x in pairs if x['gap']>0]
    ol = [x for x in pairs if x['overlap']>0]
    valid = [x for x in pairs if x['isolated']]
    quiet = [x for x in pairs if x['quiet']]
    result.update(fps=1000/result['dt'], wait_pct=100*result['wait']/result['cpu'],
                  overlap_n=len(ol),gap_n=len(pos),gap_gt1_n=sum(x['gap']>1 for x in pairs),
                  gap_sum=sum(vector(pos,'gap')),gap_dt=avg(pos,'dt'),gap_dt_max=max(vector(pos,'dt'),default=None),
                  dt_ge37_n=sum(x['dt']>=37 for x in pairs),dt_ge41_n=sum(x['dt']>=41 for x in pairs),
                  dt_ge37_pct=100*sum(x['dt']>=37 for x in pairs)/len(pairs),
                  quiet_n=len(quiet),quiet_dt=avg(quiet,'dt'),quiet_end_dt=avg(quiet,'end_dt'),
                  clean_n=len(valid),clean_dt=avg(valid,'dt'),clean_wait=avg(valid,'wait'),
                  clean_encode=avg(valid,'encode'),clean_end_dt=avg(valid,'end_dt'))
    if len(pairs)==len(a)-1:
        length = ms(a[-1]['end']-a[0]['start'])
        covered = sum(vector(a,'span'))-sum(vector(pairs,'overlap'))
        assert abs(length-covered-result['gap_sum'])<1e-6  # interval-union checksum only
        result['gap_pct'] = 100*result['gap_sum']/length
    return result

def check(ref, a, s):
    for key,field in [('fps','fps'),('dt_p95','p95_ms'),('dt_p99','p99_ms'),
                      ('dt_max','longest_ms'),('encode_p95','encoder95_ms')]:
        assert abs(s[key]-float(ref[field]))<(.000501 if key=='fps' else .0000051), (ref,key,s[key])
    # Replicate Flights.worst: subsequent presents strictly before anchor + 1 s.
    ts = vector(a,'p')
    seconds = [(bisect_left(ts,p+TICKS)-i-1,i) for i,p in enumerate(ts) if p+TICKS<=ts[-1]]
    n,i = min(seconds)
    ties = [j for d,j in seconds if d==n]
    assert (n,a[i]['t'],a[i]['id'],a[i+n]['id'])==(int(ref['worst']),float(ref['start_t']),ref['id_from'],ref['id_to'])
    return dict(worst_after_anchor=n,worst_t=a[i]['t'],worst_ties=len(ties),
                last_tied_start=a[ties[-1]]['t'],tied_start_ids=seq([a[j] for j in ties],'id'),
                tied_last_ids=seq([a[j+n] for j in ties],'id'),first_id=a[i]['id'],last_id=a[i+n]['id'],
                worst_heat=seq(a[i:i+n+1],'heat'),worst_last_t=a[i+n]['t'],next_t=a[i+n+1]['t'])

trace = {r['folder']:r for r in read(ROOT/'Trace.csv') if r['mode']=='nora'}
refs = sorted(read(ROOT/'Flights.csv'),key=lambda r:r['source'].split('-')[2:4])
assert len(trace)==len(refs)==8 and set(trace)==set(vector(refs,'folder'))
runs,look,chronology,segments,heatrows,phases = {},{},[],[],[],[]
for order,ref in enumerate(refs,1):
    folder = ref['folder']
    period,flight = folder.split('/')
    idx = int(flight[-1])
    assert idx==1+sum(z['period']==period for z in chronology)
    ident = dict(order=order,run=period+str(idx),period=period,index=idx,half='early' if idx<3 else 'late')
    a = frames(ref,trace[folder])
    assert not runs or list(runs.values())[-1][-1]['p']<a[0]['p']
    runs[order] = a
    info = measure(a)
    chronology.append(dict(**ident,source=ref['source'],thermal=seq(a,'heat'),
        heat_at_t='|'.join(f"{x['heat']}@{x['t']:.5f}" for j,x in enumerate(a) if j==0 or x['heat']!=a[j-1]['heat']),
        lead_frames=ref['lead_frames'],lead_uploads=ref['lead_uploads'],lead_missing=ref['lead_missing'],
        first_gap_t=next((x['t'] for x in a[1:] if x['gap']),None),**check(ref,a,info),**info))
    for scope in SCOPES:
        b = selection(a,scope)
        assert b and len(b)==b[-1]['serial']-b[0]['serial']+1
        def describe(b):
            return dict(**ident,scope=scope,ids=seq(b,'id'),heat=seq(b,'heat'),
                        t_first=b[0]['t'],t_last=b[-1]['t'],**measure(b))
        z = describe(b)
        if scope in W:
            lo,hi = W[scope]
            v = sorted(vector(b[1:],'dt'))
            z.update(t_left=lo,t_right=hi,p99_minus_max=q(v[:-1],.99),p95_minus_max=q(v[:-1],.95),
                upload_pattern='|'.join(f"{x['uploads']}@{x['charged_bytes']}" for x in b if x['uploads']),
                dt_end_assigned=avg(b,'dt'),
                dt_shift_minus50=measure(clipped(a,(lo-.05,hi-.05)))['dt'],
                dt_shift_plus50=measure(clipped(a,(lo+.05,hi+.05)))['dt'])
        look[order,scope] = z
        segments.append(z)
        for level in sorted(set(vector(b,'heat'))):
            c = [x for x in b if x['heat']==level]
            heatrows.append(dict(**describe(c),contiguous_blocks=1+sum(x['serial']!=y['serial']+1 for y,x in zip(c,c[1:]))))
        if scope in SCENES:
            t = b[0]['t']
            for label,lo,hi in [('entry',0,.2),('settle',.2,.5),('rest',.5,21)]:
                c = clipped(b,(t+lo,t+hi))
                phases.append(dict(**describe(c),stage=label))
write('runs.csv',chronology)
write('windows.csv',segments)
write('thermal.csv',heatrows)
write('phases.csv',phases)
print(len(runs),'flights',sum(len(x) for x in runs.values()),'frames',len(segments),'scopes')

# Equal-weight flight estimates. Mixed heat records are retained as their own category.
members = {p:[r['order'] for r in chronology if p in ('Both',r['period'])] for p in ('Day','Dusk','Both')}
keys = ['frames','n','dt','dt_p50','dt_p95','dt_p99','dt_max','dt_ge37_pct','cpu','encode',
        'encode_p95','encode_p99','wait','wait_p95','wait_p99','span','span_p95','span_p99','lag',
        'end_dt','end_dt_p95','end_dt_p99','overlap','overlap_n','gap_n','gap_sum','gap_pct',
        'uploads','charged_bytes','upload_frames','streaming','quiet_n','quiet_dt','quiet_end_dt','clean_n','clean_dt','clean_wait','clean_encode',
        'clean_end_dt','p99_minus_max','p95_minus_max','dt_end_assigned','dt_shift_minus50','dt_shift_plus50']
def mean_fields(rows):
    return {k:avg(rows,k) for k in keys if all(x.get(k) is not None for x in rows)}
def summary(ids,scope):
    return mean_fields([look[i,scope] for i in ids])
def diff(g1,g0,scope):
    a,b = summary(g1,scope),summary(g0,scope)
    return {k:a[k]-b[k] for k in a if k in b}
groups,contrasts,alternatives,paircheck = [],[],[],[]
for period,ids in members.items():
    first = [i for i in ids if chronology[i-1]['index']<=2]
    last = [i for i in ids if i not in first]
    assert max(first)<min(last)
    for scope in SCOPES:
        def group(name,g):
            if g:
                groups.append(dict(period=period,scope=scope,group=name,orders='|'.join(map(str,g)),
                    flights=len(g),**summary(g,scope)))
        group('early',first)
        group('late',last)
        group('all',ids)
        for heat in ['0','1','2','mixed']:
            group('heat_'+heat,[i for i in ids if ('mixed' if '>' in look[i,scope]['heat']
                                                   else look[i,scope]['heat'])==heat])
        def contrast(name,g1,g0):
            if not g1 or not g0:
                return
            contrasts.append(dict(period=period,scope=scope,contrast=name,
                plus='|'.join(map(str,g1)),minus='|'.join(map(str,g0)),**diff(g1,g0,scope)))
        contrast('late-early',last,first)
        if period!='Both':
            contrast('F3-F2',[ids[2]],[ids[1]])
            contrast('F4-F1',[ids[3]],[ids[0]])
            contrast('late-F2',last,[ids[1]])
            for l,e in itertools.product(last,first):
                a,b = look[l,scope],look[e,scope]
                paircheck.append(dict(period=period,scope=scope,late=l,early=e,heat_late=a['heat'],heat_early=b['heat'],
                    same_constant_heat=int(a['heat']==b['heat'] and '>' not in a['heat']),
                    same_load=int((a['uploads'],a['charged_bytes'])==(b['uploads'],b['charged_bytes'])),
                    same_pattern=int(a['upload_pattern']==b['upload_pattern']) if scope in W else None,
                    **diff([l],[e],scope)))
        contrast('heat2-heat1',[i for i in ids if look[i,scope]['heat']=='2'],[i for i in ids if look[i,scope]['heat']=='1'])
        # Drop one flight, preserving equal period weights for the combined estimate.
        for omit in (0,*ids):
            ds = []
            for p in (['Day','Dusk'] if period=='Both' else [period]):
                g1 = [i for i in last if i in members[p] and i!=omit]
                g0 = [i for i in first if i in members[p] and i!=omit]
                ds.append(diff(g1,g0,scope))
            alternatives.append(dict(period=period,scope=scope,omit=omit,**mean_fields(ds)))
write('cohorts.csv',groups)
write('contrasts.csv',contrasts)
write('omit_one.csv',alternatives)
write('pairs.csv',paircheck)

# Same flight controls. Interpolate between nearest flanking non-upload samples
# in the same scene, thermal level and within 150 ms. Keep unmatched events.
events,comparisons = [],[]
for order,a in runs.items():
    who = chronology[order-1]['run']
    for i,r in enumerate(a):
        if not r['uploads']:
            continue
        label = next((k for k,(l,h) in W.items() if l<=r['t']<h),'outside')
        event = dict(order=order,run=who,scope=label,scene=r['id'],heat=r['heat'],serial=r['serial'],
                     t=r['t'],uploads=r['uploads'],charged_bytes=r['charged_bytes'],streaming=r['stream'])
        def near(direction):
            j = i+direction
            while 1<=j<len(a):
                c = a[j]
                if (c['id'],c['heat'])!=(r['id'],r['heat']) or abs(c['t']-r['t'])>.1500001:
                    break
                if not c['uploads']:
                    return c
                j+=direction
        left,right = near(-1),near(1)
        matched = bool(left and right and i)
        event.update(matched=int(matched),left_t=left['t'] if left else None,
                     right_t=right['t'] if right else None)
        for k in ['dt','encode','wait','span','overlap','gap','end_dt','lag']:
            event[k] = r.get(k)
            if matched:
                w = (r['t']-left['t'])/(right['t']-left['t'])
                event['delta_'+k] = r[k]-((1-w)*left[k]+w*right[k])
        events.append(event)
    for scope in SCOPES:
        e = [x for x in events if x['order']==order and (scope=='all' or scope==x['scope'] or scope==x['scene'])]
        m = [x for x in e if x['matched']]
        rec = dict(order=order,run=who,scope=scope,events=len(e),matched=len(m),
                   controls=len({x[k] for x in m for k in ['left_t','right_t']}))
        if m:
            rec.update({k:avg(m,k) for k in m[0] if k.startswith('delta_')})
        comparisons.append(rec)
write('uploads.csv',events)
write('upload_checks.csv',comparisons)
print('matched upload rows',sum(vector(events,'matched')),'of',len(events))

# One row per scope for the handoff. Keep the pooled-frame result only as a bias check.
summary_rows = []
for scope in SCOPES:
    first,last = [1,2,3,4],[5,6,7,8]
    early,late = summary(first,scope),summary(last,scope)
    diff_both = diff(last,first,scope)
    early_late = [z for z in paircheck if z['scope']==scope]
    samples = [z['dt'] for z in alternatives if z['period']=='Both' and z['scope']==scope and z['omit']]
    stats = [look[i,scope] for i in runs]
    event_stats = [z for z in comparisons if z['scope']==scope and z['matched']]
    def pooled(ids):
        v = [look[i,scope] for i in ids]
        return sum(r['n']*r['dt'] for r in v)/sum(vector(v,'n'))
    info = dict(scope=scope,n_min=min(vector(stats,'n')),n_max=max(vector(stats,'n')),
        early_dt=early['dt'],late_dt=late['dt'],delta_dt=diff_both['dt'],delta_wait=diff_both['wait'],
        delta_encode=diff_both['encode'],delta_end_dt=diff_both['end_dt'],
        delta_p95=diff_both['dt_p95'],delta_p99=diff_both['dt_p99'],
        delta_clean=diff_both['clean_dt'],delta_quiet=diff_both['quiet_dt'],quiet_n=sum(vector(stats,'quiet_n')),
        omit_one_min=min(samples),omit_one_max=max(samples),delta_omit_both_F1=diff(last,[3,4],scope)['dt'],
        delta_weighted_by_n=pooled(last)-pooled(first),
        same_upload_load_pairs=sum(vector(early_late,'same_load')),
        same_upload_pattern_pairs=sum(vector(early_late,'same_pattern')) if scope in W else None,
        upload_events=sum(vector(event_stats,'matched')),upload_flights=len(event_stats),
        overlap_n=sum(vector(stats,'overlap_n')),gap_n=sum(vector(stats,'gap_n')),gap_sum=sum(vector(stats,'gap_sum')))
    for k in ['dt','end_dt','encode','wait']:
        info['upload_delta_'+k]=avg(event_stats,'delta_'+k)
    for p in ('Day','Dusk'):
        f1,f2,f3,f4 = members[p]
        info[p+'_delta_dt'] = diff([f3,f4],[f1,f2],scope)['dt']
        info[p+'_F3_minus_F2'] = diff([f3],[f2],scope)['dt']
        info[p+'_late_minus_F2'] = diff([f3,f4],[f2],scope)['dt']
    summary_rows.append(info)
write('summary.csv',summary_rows)
assert len(events)==sum(vector(chronology,'upload_frames'))
assert sum(vector(chronology,'gap_n'))==sum(vector(chronology,'n'))-sum(vector(chronology,'overlap_n'))
