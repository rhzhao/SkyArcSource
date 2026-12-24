#!/usr/bin/env python3
"""FX14. Replay saved Build 217 stage counters only. Python >= 3.9. No device APIs."""
import csv
import hashlib
import io
import json
import math
import os
from decimal import Decimal
from pathlib import Path
from statistics import fmean, median

JOB = Path(__file__).resolve().parent
D = JOB.parents[1]
os.environ["TMPDIR"] = str(JOB)
if not __debug__ or JOB != Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/FX14'):
    raise RuntimeError("Use python3 -B, inside the assigned FX14 directory")
RUNS = [
    ('stages-217-20261219-134824-42cd37', 1, 1, 'c43b084942e7eac81733b727d921c1385ddfa0440b19df60c1d08f5aa64704c6'),
    ('stages-217-20261219-134939-457116', 0, 1, '864d64469674e98122e4816d392a6817693c373c85d2da7f0b70493d3d123943'),
    ('nora-stages-217-20261219-133342-a4a657', 1, 1, '5294a92e2dc58594469a9ac81083d993b7cad4925d4cf596b622201de2a88f22'),
    ('nora-stages-217-20261219-133504-68df87', 0, 2, '78d1ba69e58868700251de61336fbfeface926343146c90e671dc49b208b9941'),
]
PASSES = {'Survey and flight': 'main', 'Planar reflection': 'planar',
          'Articulated aircraft sunlight': 'air', 'Foliage sunlight': 'leaf',
          'Cloud volume': 'cloud', 'Condensation': 'mist',
          'Edge AA and grade': 'grade', 'Composite': 'comp'}
SHOTS = (150, 264, 429, 504)  # zero based after 60-frame lead
TIMES = ('v_ms', 'f_ms', 'v_start_ms', 'f_start_ms')
POSE = 'scene city t x y z speed mach bank yaw pitch'.split()
TRACE = 'cx cy cz agl gear shot aircraft throttle'.split()
OVERLAPS = [('main', 'planar'), ('planar', 'leaf'), ('main', 'leaf'),
            ('planar', 'mist'), ('main', 'cloud'), ('main', 'main')]
SETTINGS = dict(quality='1', rt='1', fx='1', w='1536', h='1081', out_w='2853', out_h='2007',
                weather='0', low_power='0', interrupted='0', status='4', full_mirror='0',
                mist_test='0', skips='0')


def save(filename, rows):
    assert rows
    fields = list(dict.fromkeys(k for row in rows for k in row))
    dst = JOB / (filename + '.csv')
    assert not dst.is_symlink()
    with dst.open('w', encoding='utf-8', newline='') as out:
        w = csv.DictWriter(out, fieldnames=fields, lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k: f'{v:.6f}' if isinstance(v, float) else v for k, v in row.items()})


def ms(t1, t0):
    # Metal times are archived to 1e-8 s. Subtract before float conversion.
    return float((Decimal(t1) - Decimal(t0)) * 1000)


def quant(a, q):
    s = sorted(a)
    h = (len(s)-1)*q
    j = int(h)
    return s[j] + (h-j)*(s[min(j+1,len(s)-1)]-s[j])


def overlap(v, f):
    if v is None or f is None:
        return None
    a, b = v['v_start_ms'], f['f_start_ms']
    return max(0., min(a+v['v_ms'], b+f['f_ms'])-max(a,b))


def cross(a, b):
    return [a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3)]


def unit(v):
    return [x/math.hypot(*v) for x in v]


def center(eye, period, step):
    # Independent geometric check from rounded camera coordinates, not a logged cache key.
    sun = unit([-.46,.162,-1.] if period else [.63,.92,.42])
    right = unit(cross(sun, [0.,1.,0.]))
    axes = (right, cross(right, sun), sun)
    p = [sum(a*b for a,b in zip(eye, axis))/step for axis in axes]
    return tuple(round(x) for x in p), min(.5-abs(x-round(x)) for x in p)*step


def parse(run, period, heat, digest):
    nora = run.startswith('nora-')
    path = D / 'phone217' / run
    paths = ['run.json', 'data/flight.csv'] + (['data/nora.csv'] if nora else []) + ['data/stages.csv']
    data = {name:(path/name).read_bytes() for name in paths}
    assert hashlib.sha256(b''.join(data.values())).hexdigest() == digest, run
    manifest = [dict(run=run, file=k, bytes=len(v), sha256=hashlib.sha256(v).hexdigest())
                for k,v in data.items()]
    meta = json.loads(data['run.json'])
    ids = [f'{i:02d}' for i in (range(1,5) if nora else range(1+14*period, 15+14*period))]
    assert meta['run']==run and meta['build']==217 and meta['weather']==0 and meta['ids']==ids
    assert meta['mode']==('nora-stages' if nora else 'stages')
    assert meta.get('period',period)==period and not meta.get('full_mirror') and not meta.get('mist_test')
    def read(name):
        return list(csv.DictReader(io.StringIO(data['data/'+name+'.csv'].decode('utf-8'))))
    flight, counter = read('flight'), read('stages')
    trace = read('nora') if nora else []
    assert len(flight) == (690 if nora else 126)
    assert not nora or len(trace) == 690
    assert list(dict.fromkeys(r['id'] for r in flight)) == ids
    stage_map = {}
    for raw in counter:
        key = (raw['id'], int(raw['repeat']))
        tag = PASSES[raw['stage']]
        slot = stage_map.setdefault(key, {})
        assert tag not in slot, (run, key, tag)
        slot[tag] = {k:float(raw[k]) for k in TIMES}
        assert all(math.isfinite(x) and x>=0 for x in slot[tag].values())
    rows, poses, old, first = [], [], {}, {}
    for i,f in enumerate(flight):
        serial = i+1
        rep = serial if nora else i%9
        rid = f['id']
        assert all(f[k]==v for k,v in SETTINGS.items()), (run, serial)
        assert int(f['period'])==period and int(f['thermal'])==heat
        assert float(f['gpu_end_s'])>float(f['gpu_start_s'])>0
        gap = ms(f['gpu_start_s'],flight[i-1]['gpu_end_s']) if i else None
        assert i==0 or gap>0
        gpu = ms(f['gpu_end_s'],f['gpu_start_s'])
        r = dict(run=run, serial=serial, repeat=rep,
                 sample=('lead' if i<60 else 'formal') if nora else ('measured' if rep else 'warmup'),
                 **f, gpu_ms=gpu, gap_before_ms=gap)
        for k in ('cpu_ms','hud_ms','encode_ms','drawable_ms'):
            r[k]=float(f[k])
            assert math.isfinite(r[k]) and r[k]>=0
        for k in ('streaming','allocated_bytes'):
            r[k]=int(f[k])
        assert r['streaming'] in (0,1)
        if nora:
            a=trace[i]
            j=i-60
            expected=1+sum(2*j>=l+h for l,h in zip(SHOTS,SHOTS[1:]))
            assert int(a['serial'])==serial and a['id']==rid==f'{expected:02d}'
            assert a['t']==f['t'] and abs(float(f['t'])-j/30)<1e-5
            assert f['scene'].startswith('Nora-'+rid) and a['aircraft']=='Arc07'
            assert a['shot']=='0' and float(a['gear'])==0 and (j<0 or abs(float(a['throttle'])-.57)<.005)
            if j in SHOTS:
                assert abs(float(a['agl'])-(371,241,148,133)[expected-1])<1
                assert abs(float(f['speed'])-(181,206,232,246)[expected-1])<1
            r.update({k:a[k] for k in TRACE})
            r.update({k:int(a[k]) for k in ('uploads','charged_bytes','planar')})
            assert 0<=r['uploads']<=2 and (r['uploads']>0)==(r['charged_bytes']>0)
            r['j']=j
            r['anchor']=rid if j in SHOTS else None
            for step in (12,120):
                point, margin = center([float(a[k]) for k in ('cx','cy','cz')], period, step)
                r[f'snap{step}_change']=int(point!=old[step]) if i else None
                r[f'snap{step}_margin_m']=margin
                old[step]=point
        else:
            assert rid==ids[i//9] and r['streaming']==0
            assert first.setdefault(rid,tuple(f[k] for k in POSE))==tuple(f[k] for k in POSE)
        poses.append(tuple(r[k] for k in (POSE+TRACE if nora else POSE)))
        key=(rid,rep)
        assert (key in stage_map)==bool(rep), (run,key)
        slot=stage_map.pop(key,{})
        if rep:
            assert {'main','comp','grade','cloud','air'}<=slot.keys()
            if nora:
                assert int('planar' in slot)==r['planar'] and 'mist' not in slot
            # A second check independent of row numbering. Compare end timestamps,
            # never a sum of stage durations. No inferred GPU time from this value.
            c=slot['comp']
            delta=gpu-(c['f_start_ms']+c['f_ms'])
            assert abs(delta)<.002, (run, key, delta)
            r['gpu_minus_comp_end_ms']=delta
        for tag in PASSES.values():
            for k in TIMES:
                r[tag+'_'+k]=slot.get(tag,{}).get(k)
        for v,b in OVERLAPS:
            r[v+'_v_'+b+'_f_overlap_ms']=overlap(slot.get(v),slot.get(b))
        rows.append(r)
    assert not stage_map
    measured = [r for r in rows if r['repeat']]
    audit = dict(run=run, period=period, thermal=heat, flight_rows=len(rows), telemetry_rows=len(trace),
                 counter_rows=len(counter), matched_keys=len(measured), warmup_or_lead=60 if nora else 14,
                 retained=630 if nora else 112, missing_or_duplicate_keys=0, skips=0,
                 bad_present_all=sum(float(r['present_s'])<=0 for r in rows),
                 bad_present_retained=sum(float(r['present_s'])<=0 for r in rows if r['sample'] in ('formal','measured')),
                 max_abs_gpu_minus_comp_end_ms=max(abs(r['gpu_minus_comp_end_ms']) for r in measured),
                 min_inter_gpu_gap_ms=min(r['gap_before_ms'] for r in rows[1:]),
                 **{tag+'_n':sum(r[tag+'_f_ms'] is not None for r in measured) for tag in PASSES.values()})
    return rows, audit, poses, manifest


def vals(rows, k):
    return [r[k] for r in rows if r.get(k) is not None]


def common(rows):
    a,b=rows[0],rows[-1]
    d=dict(run=a['run'],period=a['period'],thermal=a['thermal'],n=len(rows),id0=a['id'],id1=b['id'],
           s0=a['serial'],s1=b['serial'],t0=a['t'],t1=b['t'],
           pending_n=sum(r['streaming'] for r in rows),peak_metal_bytes=max(r['allocated_bytes'] for r in rows))
    if 'uploads' in a:
        d.update(upload_frames=sum(r['uploads']>0 for r in rows), uploads=sum(vals(rows,'uploads')),
                 charged_bytes=sum(vals(rows,'charged_bytes')),
                 upload_and_pending_n=sum(r['uploads']>0 and r['streaming']==1 for r in rows))
    return d


def summary(rows, label):
    d=dict(scope=label, **common(rows))
    d['main_f_largest_fragment_n']=sum(r['main_f_ms']>=max(
        r[tag+'_f_ms'] or 0 for tag in PASSES.values()) for r in rows)
    d['main_f_over_gpu_ratio_p50']=median(r['main_f_ms']/r['gpu_ms'] for r in rows)
    for k in ('gpu_ms','main_f_ms','cpu_ms','encode_ms','drawable_ms','hud_ms','gap_before_ms'):
        a=vals(rows,k)
        if a:
            d.update({k+'_mean':fmean(a), k+'_p50':median(a), k+'_p95':quant(a,.95),
                      k+'_p99':quant(a,.99),k+'_max':max(a)})
    for k in ('gpu_ms','main_f_ms','cpu_ms','encode_ms'):
        d[k+'_peak_serial']=max(rows,key=lambda r:r[k])['serial']
    for tag in PASSES.values():
        d[tag+'_n']=len(vals(rows,tag+'_f_ms'))
        for kind in ('v','f'):
            k=tag+'_'+kind+'_ms'
            a=vals(rows,k)
            if a:
                d[k+'_mean']=fmean(a)
                d[k+'_p50']=median(a)
                d[k+'_p95']=quant(a,.95)
                d[k+'_max']=max(a)
    for v,b in OVERLAPS:
        k=v+'_v_'+b+'_f_overlap_ms'
        a=vals(rows,k)
        if a:
            d[k+'_mean']=fmean(a)
            d[k+'_p50']=median(a)
            d[k+'_gt_1us_n']=sum(x>.001 for x in a)
    return d


def rolling(rows):
    windows=[]
    for i in range(661):
        w=rows[i:i+30]
        d=dict(formal=int(i>=60),**common(w))
        for k in ('gpu_ms','main_f_ms','main_v_ms','planar_f_ms','planar_v_ms',
                  'main_v_planar_f_overlap_ms','cpu_ms','encode_ms','drawable_ms','gap_before_ms'):
            d[k+'_mean']=fmean(vals(w,k))
        d['leaf_n']=len(vals(w,'leaf_f_ms'))
        windows.append(d)
    for k in ('gpu','main_f'):
        ranked=sorted((w for w in windows if w['formal']),key=lambda w:-w[k+'_ms_mean'])
        for rank,w in enumerate(ranked,1):
            w[k+'_formal_rank']=rank
    return windows


def nora_analysis(rows, out):
    def window(label,a,b):
        assert 1<=a<=b<=690
        sl=rows[a-1:b]
        out['nora_windows'].append(summary(sl,label))
        return sl

    window('all',1,690)
    window('lead',1,60)
    formal=window('formal',61,690)
    window('entry_0_0.2',61,66)
    window('entry_0.2_0.5',67,75)
    window('from_0.5',76,690)
    for n,shot in enumerate(SHOTS,1):
        rid=f'{n:02d}'
        section=[r for r in formal if r['id']==rid]
        s0,s1=section[0]['serial'],section[-1]['serial']
        assert s1-s0+1==len(section)
        window('section_'+rid,s0,s1)
        a=shot+61
        out['nora_anchors'].append(rows[a-1])
        out['nora_near30'].extend(window('near_'+rid,a-15,a+14))
    transition=window('03_to_04',490,565)
    out['nora_transition'].extend(transition)
    window('03_to_boundary',490,527)
    window('boundary_to_04',528,565)
    window('boundary_30',513,542)
    window('03_last30',498,527)
    window('04_first30',528,557)
    scans=rolling(rows)
    out['nora_rolling30'].extend(scans)
    for metric in ('gpu','main_f'):
        win=next(w for w in scans if w.get(metric+'_formal_rank')==1)
        assert win['s0']==max(scans,key=lambda w:w[metric+'_ms_mean'])['s0']
        worst=window('worst30_'+metric,win['s0'],win['s1'])
        if metric=='gpu':
            gpu_worst=worst
            out['nora_worst30'].extend(worst)
        tr=max((w for w in scans if w['s0']>=490 and w['s1']<=565),key=lambda w:w[metric+'_ms_mean'])
        window('03_to_04_worst30_'+metric,tr['s0'],tr['s1'])
    # Discrete outliers are a different question from the most expensive continuous sequence.
    for rank,r in enumerate(sorted(formal,key=lambda x:-x['gpu_ms'])[:30],1):
        out['nora_top30_gpu'].append(dict(rank=rank,**r))
    for scope,s in [('formal',formal),('03_to_04',transition),
                    ('worst30_gpu',gpu_worst)]:
        for condition in ['all','upload','no_upload','pending','clear','upload_pending',
                          'upload_clear','no_upload_pending','no_upload_clear','leaf','no_leaf']:
            def include(r):
                u=r['uploads']>0
                p=bool(r['streaming'])
                leaf=r['leaf_f_ms'] is not None
                return {'all':True, 'upload':u,'no_upload':not u,'pending':p,'clear':not p,
                        'upload_pending':u and p, 'upload_clear':u and not p,
                        'no_upload_pending':not u and p,'no_upload_clear':not u and not p,
                        'leaf':leaf,'no_leaf':not leaf}[condition]
            group=[r for r in s if include(r)]
            if group:
                out['nora_stream'].append(dict(condition=condition, **summary(group,scope)))
    for step in (12,120):
        key=f'snap{step}_change'
        for scope,sl in [('with_lead_except_first',rows[1:]), ('formal',formal), ('03_to_04',transition)]:
            shift=[r for r in sl if r[key]]
            no_pass=[r for r in shift if r['leaf_f_ms'] is None]
            extra=[r for r in sl if not r[key] and r['leaf_f_ms'] is not None]
            out['nora_leaf'].append(dict(scope=scope, step_m=step, **common(sl),
                leaf_n=len(vals(sl,'leaf_f_ms')), snap_changed=len(shift),
                changed_with_leaf=len(shift)-len(no_pass),changed_without_leaf=len(no_pass),
                leaf_without_change=len(extra),extra_with_upload=sum(r['uploads']>0 for r in extra),
                extra_with_pending=sum(r['streaming'] for r in extra),
                min_snap_margin_m=min(vals(sl,f'snap{step}_margin_m')),
                within_3mm_n=sum(r[f'snap{step}_margin_m']<=.003 for r in sl)))


def main():
    outputs={name:[] for name in ('inputs','audit','fixed_frames','fixed','nora_frames','nora_anchors',
                                  'nora_windows','nora_near30','nora_transition','nora_rolling30',
                                  'nora_worst30','nora_top30_gpu',
                                  'nora_stream','nora_leaf')}
    poses={}
    for run,period,heat,digest in RUNS:
        rows,audit,pose,manifest=parse(run,period,heat,digest)
        nora=run.startswith('nora-')
        assert poses.setdefault(nora,pose)==pose, 'time-of-day pose mismatch'
        outputs['inputs'].extend(manifest)
        outputs['audit'].append(audit)
        if nora:
            outputs['nora_frames'].extend(rows)
            nora_analysis(rows,outputs)
        else:
            outputs['fixed_frames'].extend(rows)
            for i in range(14):
                cold=rows[9*i]
                group=rows[9*i+1:9*i+9]
                assert [r['repeat'] for r in group]==list(range(1,9))
                outputs['fixed'].append(dict(id=cold['id'],scene=cold['scene'],warmup_serial=cold['serial'],
                    warmup_gpu_ms=cold['gpu_ms'],warmup_cpu_ms=cold['cpu_ms'],warmup_encode_ms=cold['encode_ms'],
                    **summary(group,'repeats_1_8')))
    for name,rows in outputs.items():
        save(name,rows)
        print(f'{name}.csv  {len(rows):4d} rows')
    print('PASS: fixed and continuous stage/telemetry alignment, hashes, settings, poses and end timestamps')


if __name__=='__main__':
    main()
