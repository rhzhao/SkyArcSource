#!/usr/bin/env python3
"""Build 216, read-only input. Run with python3 -B audit.py [dusk-run day-run city-run]."""
import bisect, csv, json, math, statistics as st, sys
from collections import defaultdict
from statistics import mean
from pathlib import Path

OUT = Path(__file__).resolve().parent
D = OUT.parents[1]
DEFAULT = [D/'phone216'/x for x in ('stages-216-20261219-123837-409fad',
                                    'stages-216-20261219-123852-bb005b')]
DEFAULT += [D.parent/'Arc49/phone216/city/city-216-20261219-123645-b06fab']
MAIN, MIR = 'Survey and flight', 'Planar reflection'
POSE = 'scene t x y z speed mach bank yaw pitch'.split()
CONFIG = 'quality rt fx w h out_w out_h weather mist_test full_mirror low_power interrupted'.split()
med = st.median

def read(path):
    with path.open(encoding='utf-8') as f:
        return list(csv.DictReader(f))

def save(name, rows):
    with (OUT/name).open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in row.items()})

def load(root, mode, period):
    run = json.loads((root/'run.json').read_text())
    assert (run['build'],run['mode'],run['run']) == (216,mode,root.name)
    log = (root/'launch.log').read_text()
    rows = read(root/'data/flight.csv')
    assert 'hardware RT • 5038538 triangles' in log and 'Apple A20 Pro GPU' in log
    assert f'Duo done rows={len(rows)} interrupted=false' in log
    groups = defaultdict(list)
    for line, raw in enumerate(rows,2):
        r = {k:(v if k in ('scene','id') else float(v)) for k,v in raw.items()}
        assert [r[k] for k in CONFIG] == [1,1,1,1536,1081,2853,2007,0,0,0,0,0]
        assert r['period']==period and r['status']==4 and r['gpu_end_s']>r['gpu_start_s']>0
        r.update(line=line, gpu=1000*(r['gpu_end_s']-r['gpu_start_s']))
        groups[r['id']].append(r)
    assert list(groups)==run['ids']
    print(root, len(rows), 'rows, nonpositive present', sum(float(r['present_s'])<=0 for r in rows))
    return groups

def drift(v):
    return 100*(med(v[4:])/med(v[:4])-1)

def fixed(root, period, poses, shots, bounds):
    groups=load(root,'stages',period)
    assert len(groups)==14
    by=defaultdict(dict)
    raw=read(root/'data/stages.csv')
    for r in raw:
        key=(r['id'],int(r['repeat']))
        assert r['stage'] not in by[key]
        s={k:float(v) for k,v in r.items() if k.endswith('_ms')}
        for p in ('v','f'):
            assert s[p+'_ms']>0 and s[p+'_start_ms']>=0
            s[p+'_end_ms']=s[p+'_start_ms']+s[p+'_ms']
        by[key][r['stage']]=s
    summary=read(root/'data/summary.csv')
    expected={(r['id'],r['stage']):r for r in summary}
    assert len(expected)==len(summary) and len(raw)==8*len(summary)
    for i,g in groups.items():
        c,*warm=g
        assert len(warm)==8 and all(r['skips']==0 for r in g)
        pose=tuple(c[k] for k in POSE)
        assert all(tuple(r[k] for k in POSE)==pose for r in g)
        assert poses.setdefault((int(i)-1)%14,pose)==pose
        series=[by[i,j] for j in range(1,9)]  # flight row 0 is excluded by stages.rs
        assert all(set(s)==set(series[0]) for s in series)
        for label in series[0]:
            sample=[s[label] for s in series]
            vals={k:med(p[k] for p in sample) for k in sample[0]}
            ref=expected.pop((i,label))
            assert int(ref['samples'])==8
            for k,o in zip(('v_ms','f_ms','v_start_ms','f_start_ms'),('vertex_ms','fragment_ms','start_v_ms','start_f_ms')):
                assert abs(vals[k]-float(ref[o]))<=0.00005001
            bounds.append(dict(id=i,stage=label,**vals,
                v_max=max(s['v_ms'] for s in sample),
                f_min=min(s['f_ms'] for s in sample), f_max=max(s['f_ms'] for s in sample),
                f_drift_pct=drift([s['f_ms'] for s in sample])))
        gpu=[r['gpu'] for r in warm]
        main=[s[MAIN] for s in series]
        overlaps=[]; leads=[]; main_gap=[]
        for s in series:
            end=s[MAIN]['v_end_ms']
            if MIR in s:
                m,v=s[MIR],s[MAIN]
                overlaps.append(max(0,min(m['f_end_ms'],v['v_end_ms'])-max(m['f_start_ms'],v['v_start_ms'])))
                leads.append(v['v_end_ms']-m['f_end_ms'])
                end=max(end,m['f_end_ms'])
            main_gap.append(s[MAIN]['f_start_ms']-end)
        error=max(abs(s['Composite']['f_end_ms']-t) for s,t in zip(series,gpu))
        shots.append(dict(id=i,scene=c['scene'],t=c['t'],y=c['y'],line0=c['line'],
            thermal='|'.join(sorted({str(int(r['thermal'])) for r in g})),
            no_present_reps='|'.join(str(n) for n,r in enumerate(g) if r['present_s']<=0),
            streaming=sum(r['streaming'] for r in g),cold_cpu=c['cpu_ms'],cold_enc=c['encode_ms'],cold_gpu=c['gpu'],
            cpu_max=max(r['cpu_ms'] for r in warm),drawable_max=max(r['drawable_ms'] for r in warm),
            enc_med=med(r['encode_ms'] for r in warm),gpu_med=med(gpu),gpu_min=min(gpu),gpu_max=max(gpu),
            gpu_drift_pct=drift(gpu),main_v=med(s['v_ms'] for s in main),main_f=med(s['f_ms'] for s in main),
            mirror_f=med(s[MIR]['f_ms'] for s in series) if leads else None,
            overlap_mirror_f_main_v=med(overlaps) if leads else None,
            main_v_end_minus_mirror_f_end=med(leads) if leads else None,
            mirror_f_ends_first=sum(l>=0 for l in leads) if leads else None,
            main_f_minus_later_end=med(main_gap),
            aa_end_to_composite_f=med(s['Composite']['f_start_ms']-s['Edge AA and grade']['f_end_ms'] for s in series),
            gpu_end_abs_err_max=error))
    assert not expected
    print('Checked',len(summary),'stage summaries,',len(raw),'stage records')

def percentile(v,p):
    return sorted(v)[math.ceil(p*len(v))-1]

def measure(i,label,rows):
    """Use only gaps with both endpoints in this slice and same leg."""
    gaps=[]; windows=[]; overlaps=[]; end_gaps=[]; shown=0
    for leg in dict.fromkeys(r['id'] for r in rows):
        g=[r for r in rows if r['id']==leg]
        valid=[r for r in g if r['present_s']>0]
        times=[r['present_s'] for r in valid]
        assert times==sorted(set(times)) and len(times)>1
        shown+=len(times)
        gaps.extend((1000*(b['present_s']-a['present_s']),leg,b['t']) for a,b in zip(valid,valid[1:]))
        windows.extend((bisect.bisect_right(times,t+1)-j-1,leg,valid[j]['t'])
                       for j,t in enumerate(times) if t+1<=times[-1])
        assert all(a['gpu_start_s']<b['gpu_start_s'] and a['gpu_end_s']<b['gpu_end_s'] for a,b in zip(g,g[1:]))
        end_gaps.extend(1000*(b['gpu_end_s']-a['gpu_end_s']) for a,b in zip(g,g[1:]))
        overlaps.extend(1000*max(0,min(a['gpu_end_s'],b['gpu_end_s'])-max(a['gpu_start_s'],b['gpu_start_s']))
                        for a,b in zip(g,g[1:]))
    worst,wid,wt=min(windows,default=(None,None,None))
    longest,lid,lt=max(gaps)
    delta=[x[0] for x in gaps]
    v=lambda k:[r[k] for r in rows]
    hud=[x for x in v('hud_ms') if x>0]
    return dict(id=i,slice=label,n=len(rows),frames=shown,seconds=sum(delta)/1000,fps=1000*len(delta)/sum(delta),
        worst_1s=worst,worst_leg=wid,worst_t=wt,p50=percentile(delta,.5),p95=percentile(delta,.95),
        p99=percentile(delta,.99),longest=longest,long_leg=lid,long_t=lt,over_33ms_pct=100*sum(d>33.5 for d in delta)/len(delta),
        gpu_med=med(v('gpu')),gpu_p95=percentile(v('gpu'),.95),overlaps=sum(o>0 for o in overlaps),
        overlap_med=med(overlaps),gpu_end_step_mean=mean(end_gaps),cpu_mean=mean(v('cpu_ms')),
        drawable_mean=mean(v('drawable_ms')),cpu_p95=percentile(v('cpu_ms'),.95),encode_p95=percentile(v('encode_ms'),.95),
        hud_p95=percentile(hud,.95) if hud else 0,drawable_p95=percentile(v('drawable_ms'),.95),
        cpu_ex_drawable_p95=percentile([r['cpu_ms']-r['drawable_ms'] for r in rows],.95),
        thermal_min=min(v('thermal')),thermal_max=max(v('thermal')),peak_mib=max(v('allocated_bytes'))/1048576,
        streaming_pct=st.mean(v('streaming'))*100,skipped=sum(v('skips')),missing=len(rows)-shown,bad_gpu=0)

def city(root):
    data=load(root,'city',1)
    sections=[]; events=[]; allrows=[]
    assert list(data)==['20','21']
    for i,g in data.items():
        allrows+=g
        assert all(a['t']<b['t'] for a,b in zip(g,g[1:]))
        end=5 if i=='20' else 7
        for label,a,b in [('preroll',-2,0),('entry',0,.2),('approach',.2,.5),('steady',.5,end),
                          ('first_steady_s',.5,1.5),('last_s',end-1,end),('formal',0,end),('incl_preroll',-2,end)]:
            sections.append(measure(i,label,[r for r in g if a<=r['t']<b]))
        for th in sorted({r['thermal'] for r in g}):
            s=[r for r in g if r['t']>=.5 and r['thermal']==th]
            if len(s)>=2:
                assert len(s)==s[-1]['line']-s[0]['line']+1
                sections.append(measure(i,f'steady_heat{int(th)}',s))
        maxima={k:max(x[k] for x in g) for k in ('cpu_ms','drawable_ms','gpu')}
        for j,r in enumerate(g):
            prev=g[j-1] if j else None
            gap=1000*(r['present_s']-prev['present_s']) if prev and min(prev['present_s'],r['present_s'])>0 else None
            flags=[k for k,c in [('start',not j),('missing',r['present_s']<=0),('skips',r['skips']),
                ('thermal',prev and prev['thermal']!=r['thermal']),('long',(gap or 0)>33.5),
                ('gpu_max',r['gpu']==maxima['gpu']),('cpu_max',r['cpu_ms']==maxima['cpu_ms']),
                ('drawable_max',r['drawable_ms']==maxima['drawable_ms'])] if c]
            flags+=[f'enter_{x}' for x in (0,.2,.5) if prev and prev['t']<x<=r['t']]
            if flags:
                events.append(dict(flags='|'.join(flags),gap=gap,**{k:r[k] for k in
                  'line id t thermal cpu_ms encode_ms drawable_ms gpu streaming skips present_s'.split()}))
    sections+=[measure('all','formal',[r for r in allrows if r['t']>=0]),measure('all','incl_preroll',allrows),
               measure('20','first60',allrows[:60])]
    refs=read(root/'data/results.csv')
    for r in refs:
        s=next(z for z in sections if z['slice']=='formal' and z['id']==(r['id'] if r['id'] in data else 'all'))
        for k in r.keys()-{'id','period','scene'}:
            assert round(s[k],3)==float(r[k]),(k,s[k],r[k])
    print('Checked',len(refs),'city summaries')
    save('city.csv',sections); save('events.csv',events)

if __name__=='__main__':
    dusk,day,motion=map(Path,sys.argv[1:] or DEFAULT)
    shots=[]; bounds=[]; poses={}
    fixed(dusk,1,poses,shots,bounds)
    fixed(day,0,poses,shots,bounds)
    assert len(poses)==14 and max(r['gpu_end_abs_err_max'] for r in shots)<0.001
    print('Checked 14 matching poses. All logs A20 Pro, HW RT 5038538, q1 1536x1081 -> FX 2853x2007')
    city(motion)
    save('fixed.csv',shots); save('bounds.csv',bounds)
    print('Maximum Composite end vs GPU duration error (ms)',max(r['gpu_end_abs_err_max'] for r in shots))
