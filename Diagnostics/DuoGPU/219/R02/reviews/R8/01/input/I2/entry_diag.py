#!/usr/bin/env python3
"""Read-only descriptive entry windows. No launch, device I/O or score adjustment."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median
import map_replay as history

HERE=Path(__file__).resolve().parent
N=runpy.run_path(str(HERE/'duo-nora.py'))
M=runpy.run_path(str(HERE/'duo-map-cut.py'))
require=N['require']


def summary(rows,field):
    seq=[r[field] for r in rows if r.get(field) is not None]
    return dict(count=len(seq),median=median(seq) if seq else None,maximum=max(seq,default=None))


def nora(path):
    require((path/'complete.json').is_file() and not (path/'complete.json').is_symlink(),
            'Requires a closed Nora run')
    checked=N['validate'](path)
    flight,trace=[N['read'](path/'data'/name) for name in ('flight.csv','nora.csv')]
    rows=[]
    for i,(f,t) in enumerate(zip(flight,trace)):
        clock=float(f['t'])
        a,b=float(f['gpu_start_s']),float(f['gpu_end_s'])
        heat=int(f['thermal'])
        gap=1000*(a-rows[-1]['gpu_end_s']) if i else None
        load=int(t['uploads'])>0 or int(t['charged_bytes'])>0
        tags=[]
        if load:
            tags.append('entry_upload')
        if i and heat!=rows[-1]['thermal']:
            tags.append('thermal_shift')
        if gap is None:
            tags.append('no_predecessor')
        elif gap<0:
            tags.append('overlap')
        elif gap>5 and not load:
            tags.append('gap_over_5ms_no_upload')
        elif not tags and f['streaming']=='0':
            tags.append('steady_load')
        if f['streaming']=='1':
            tags.append('streaming')
        rows.append(dict(serial=i+1,t=clock,gpu_start_s=a,gpu_end_s=b,gpu_ms=1000*(b-a),
                         submit_s=float(t['submit_s']),cpu_ms=float(f['cpu_ms']),thermal=heat,
                         uploads=int(t['uploads']),charged_bytes=int(t['charged_bytes']),
                         inter_frame_gpu_gap_ms=gap,tags=tags,gpu_duty_10=None))
        ten=rows[-10:]
        if len(ten)==10 and all(r['inter_frame_gpu_gap_ms']>=0 for r in ten[1:]):
            rows[-1]['gpu_duty_10']=sum(r['gpu_ms'] for r in ten)/(1000*(b-ten[0]['gpu_start_s']))
    windows={}
    for name,lo,hi in [('lead',-math.inf,0),('0..0.2',0,.2),('0.2..0.5',.2,.5),('0.5..21',.5,21)]:
        part=[r for r in rows if lo<=r['t']<hi]
        windows[name]=dict(count=len(part),tags=Counter(t for r in part for t in r['tags']),
                           **{k:summary(part,k) for k in ('gpu_ms','cpu_ms','inter_frame_gpu_gap_ms','gpu_duty_10')})
    return dict(identity={k:checked[k] for k in ('run','build','mode','arm','quality','period','seal',
                    'lead_frames','lead_uploads','recovery','zero_present','missing_callbacks')},
                original_exclude=checked.get('exclude'),windows=windows,frames=rows)


def load(phases,events):
    marks=[p for p in phases if p['phase']=='content_digest']
    require(len(marks)<=1,'Ambiguous digest phase')
    stamp=cost=None
    if marks:
        stamp=marks[0]['ms']
        value=[t.split('=',1)[1] for t in marks[0]['extra'].split() if t.startswith('hash_ms=')]
        require(len(value)<=1,'Repeated hash_ms')
        if value and value!=['unmeasured']:
            require(re.fullmatch(r'\d+(\.\d+)?',value[0]) and math.isfinite(float(value[0])),'Bad hash_ms')
            cost=float(value[0])
    def duration(r):
        return (r['s']-r['start_s'])*1000
    def io(phase):
        return next((duration(r) for r in events if r['event']=='notes' and r['phase']==phase and r['ok']),None)
    times=[duration(r) for r in events if r['event']=='texture']
    start=next((r['s'] for r in events if r['event']=='renderer'),None)
    ready=next((r['s'] for r in events if r['event']=='ready'),None)
    return dict(renderer_to_ready_ms=1000*(ready-start) if start is not None and ready is not None else None,
                content_digest_mark_ms=stamp,hash_ms=cost,read_ms=io('read'),decode_ms=io('decode'),
                texture_cpu_ms=sum(times) if times else None,texture_count=len(times),
                load_phases=phases,overlapping_intervals_not_added=True)


def map_rows(frames,previous):
    data=[]
    for frame in frames:
        start,end=frame['gpu_start_s'],frame['gpu_end_s']
        gap=1000*(start-previous) if previous is not None else None
        active=frame['uploads']>0 or frame['streaming']
        data.append(dict(serial=frame['serial'],active=active,gpu_ms=1000*(end-start),
                         cpu_to_submit_ms=1000*(frame['submit_s']-frame['start_s']),
                         inter_frame_gpu_gap_ms=gap,overlap=gap<0 if gap is not None else None,
                         uploads=frame['uploads'],charged_bytes=frame['charged_bytes']))
        previous=end
    split={}
    for state,active in [('stream',True),('quiet',False)]:
        subset=[r for r in data if r['active']==active]
        split[state]={k:summary(subset,k) for k in ('gpu_ms','cpu_to_submit_ms')}
    def excess(key):
        s,q=[split[k][key] for k in ('stream','quiet')]
        return s['median']-q['median'] if s['count'] and q['count']>=3 else None
    return dict(frames=data,split=split,entry_stream_ms={k:excess(k) for k in ('gpu_ms','cpu_to_submit_ms')},
                thermal='unknown',cut_gap_ms=data[0]['inter_frame_gpu_gap_ms'] if data else None)


def archive(path):
    r=history.replay(path)
    meta,raw,_,receipt=history.archive(path)
    require(receipt==r['receipt_sha256'],'Archive changed')
    events,_=history.parse(raw[r['evidence']],meta['run'],r['evidence']=='launch.log')
    out={k:r[k] for k in ('run','entry','period','quality','original','r3','stop','view_evidence',
              'first_screen','display','gpu_completed_map_serials','zero_present_map_serials',
              'final_settled_display','export','map_submissions','receipt_sha256')}
    out['load']=load(r['streaming']['load_phases'],events)
    out['streaming']={k:r['streaming'][k] for k in ('uploads','charged_bytes','peak_missing','last_snapshot_settled')}
    callbacks=r['callbacks']
    prior=next((v['complete'][0]['gpu_end_s'] for v in callbacks if v['phase']=='flight'
                and v['serial']==60 and v['gpu']=='completed'),None)
    frames=[dict(v['submissions'][0],**{k:v['complete'][0][k] for k in ('gpu_start_s','gpu_end_s')})
            for v in callbacks if v['phase']=='map' and v['gpu']=='completed' and len(v['submissions'])==1]
    if [v['serial'] for v in frames]==list(range(1,r['map_submissions']+1)):
        out['observed']=map_rows(frames,prior)
    out['paired']=False
    return out


def pair(flight,cold):
    matched=M['pair'](flight,cold)
    result=dict(full60=matched['full60'],entry_gpu_cold_ms=None,dvfs_regime_flag='unknown')
    for name,path in [('flight',flight),('cold',cold)]:
        meta=json.loads((path/'run.json').read_text())
        text=(path/'launch.log').read_bytes().decode(errors='replace')
        info,tables,_=M['analyze'](meta,text)
        require(info==matched[name],'Run changed after pairing')
        previous=tables['flight.csv'][-1]['gpu_end_s'] if name=='flight' else None
        result[name]=dict(run=info['run'],status=info['status'],load=load(tables['load.csv'],tables['startup.csv']),
                          **map_rows(tables['first60.csv'],previous))
    a,b=[result[k]['split']['quiet']['gpu_ms'] for k in ('flight','cold')]
    ratio=max(a['median'],b['median'])/min(a['median'],b['median']) if min(a['count'],b['count'])>=3 else None
    result['quiet_median_ratio']=ratio
    result['quiet_ratio_ge_1_35']=ratio>=1.35 if ratio is not None else None
    result['cut_gap_over_5ms']=result['flight']['cut_gap_ms']>5
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--nora',type=Path)
    g.add_argument('--map',type=Path)
    g.add_argument('--map-root',type=Path)
    ap.add_argument('--control',type=Path)
    o=ap.parse_args()
    if bool(o.map)!=bool(o.control):
        ap.error('--map FLIGHT requires --control COLD')
    if o.nora:
        body=nora(o.nora)
    elif o.map_root:
        body=[archive(p) for p in history.scan(o.map_root)]
        require(body and len({r['run'] for r in body})==len(body),'Missing or duplicate archive')
    else:
        body=pair(o.map,o.control)
    print(json.dumps(dict(diagnostic_only=True,frequency='unknown',fps_adjusted=False,
                          acceptance=False,data=body),ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
