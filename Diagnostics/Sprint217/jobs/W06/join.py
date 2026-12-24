#!/usr/bin/env python3
"""Single-scene, serial offscreen captures only. Never pair by wall time or csv row number."""
from pathlib import Path
import csv, json, math, re, sys

def need(ok, message):
    if not ok:
        raise ValueError(message)

def read(path, fields):
    with path.open(newline='', encoding='utf8') as f:
        c=csv.DictReader(f,strict=True)
        head=c.fieldnames or []
        need(head and len(set(head))==len(head) and all(head),f'{path.name}: ambiguous header')
        missing=set(fields.split())-set(head)
        need(not missing,f'{path.name}: missing {sorted(missing)}')
        rows=list(c)
        need(rows and all(None not in r and all(v and v==v.strip() for v in r.values()) for r in rows),f'{path.name}: empty/ragged')
        return rows

def num(r,key):
    x=float(r[key])
    need(math.isfinite(x) and x>=0, f'nonfinite or negative {key}')
    return x

def count(r,key):
    need(re.fullmatch('0|[1-9][0-9]*',r[key]), f'invalid integer {key}')
    return int(r[key])

def check(path):
    need((path/'ok').is_file(),'incomplete capture')
    nora=(path/'run.json').is_file()
    need(nora != (path/'inputs.json').is_file(),'missing/ambiguous metadata')
    meta=json.loads((path/('run.json' if nora else 'inputs.json')).read_text())
    spec=meta['spec'].split(':')
    if nora:
        variant,period,q,mode,tag=spec
        need(mode in ('stream','stages') and period in ('0','1'),'unsupported Nora mode')
        expected=list(range(-60,630))
        fields='frame t period gear proof x y z cx cy cz'
    else:
        variant,mode,q,ids,*rest=spec
        need(mode=='stream','non-stream mode (settle/warmups/ABBA)')
        ids=ids.split(',')
        need(all(re.fullmatch('0[1-9]|[1-4][0-9]|5[0-6]',i) for i in ids) and len(set(ids))==len(ids),'missing/duplicate original ID')
        continuous=meta.get('flight_arm')
        need(continuous is None or (q=='2' and continuous in ('A','B')),'unrecognized flight arm')
        expected=[]
        for i in ids:
            leg=(int(i)-1)%14
            start=0 if not continuous or 1<=leg<=4 else -60
            stop=30*[9,8,6,5,8,5,7,5,5,5,5,5,5,12][leg] if continuous else 60
            expected.extend((i,tick) for tick in range(start,stop))
        fields='ms weather vis rep slot arm frame sea'
    need(q in ('1','2'),'quality')
    a=read(path/'raw.csv','serial id pending encode_ms gpu_ms quality lib heat '+fields)
    b=read(path/'stream.csv','seq t_ms settle steps advance_us wait_us gen_worker gen_worker_us gen_inline stale stale_gen_us uploads upload_us upload_charged_bytes upload_failed upload_skipped evicted evicted_bytes requested jobs_in_flight active charged_bytes limit_bytes pending stopped')
    need(len(a)==len(b)==len(expected),f'lengths raw={len(a)}, stream={len(b)}, expected={len(expected)}')
    # Each process creates one Stream and one Scene. No pump, settle, dropped
    # drawable or omitted warmups are permitted in these two loop protocols.
    lookup={}
    active=charged=jobs=0
    previous_end=-1
    for j,s in enumerate(b):
        seq=count(s,'seq')
        need(seq==j and seq not in lookup,f'seq gap/duplicate/order {j}')
        lookup[seq]=s
        need((s['settle'],s['steps'],s['stopped'],s['gen_inline'])==('0','1','0','0'),f'not continuous seq={j}')
        need(s['pending'] in ('0','1'),f'pending seq={j}')
        take=count(s,'gen_worker')
        need(take<=min(2,jobs) and take==sum(count(s,k) for k in ('uploads','upload_failed','upload_skipped','stale')),f'worker count seq={j}')
        need(num(s,'stale_gen_us')<=num(s,'gen_worker_us'),f'stale time seq={j}')
        jobs+=count(s,'requested')-take
        active+=count(s,'uploads')-count(s,'evicted')
        charged+=count(s,'upload_charged_bytes')-count(s,'evicted_bytes')
        need((jobs,active,charged)==tuple(count(s,k) for k in ('jobs_in_flight','active','charged_bytes')) and charged<=count(s,'limit_bytes'),f'ledger seq={j}')
        need(not jobs or s['pending']=='1',f'jobs seq={j}')
        need(num(s,'wait_us')+num(s,'upload_us')<=num(s,'advance_us')+0.16,f'CPU timing seq={j}')
    stages={}
    stage_runs=set()
    if nora and mode=='stages':
        for r in read(path/'stages.csv','repeat id stage v_ms f_ms'):
            stage_runs.add(r.get('run_id'))
            k=count(r,'repeat')
            need(1<=k<=len(a) and r['id']==a[k-1]['id'],f'stage ID/repeat {k}')
            group=stages.setdefault(k,{})
            need(r['stage'] not in group,f'duplicate stage {k}')
            group[r['stage']]=[num(r,'v_ms'),num(r,'f_ms')]
        need(len(stages)==len(a) and all('Survey and flight' in g for g in stages.values()),'incomplete main stage')
    result=[]
    for j,r in enumerate(a):
        serial=count(r,'serial')
        need(serial==j+1, f'serial gap/duplicate/order {j+1}')
        s=lookup[serial-1]
        if nora:
            tick=expected[j]
            id_=1+sum(2*tick>=v for v in (414,693,921))
            need(r['id']==f'{id_:02}' and r['frame']==str(tick) and abs(float(r['t'])-tick/30)<0.000003,f'Nora pose {serial}')
            need(r['gear']=='0' and r['period']==period and r['proof']==str(int(variant not in ('A','M03stable'))),f'Nora settings {serial}')
            need(all(math.isfinite(float(r[k])) for k in 'x y z cx cy cz'.split()),f'camera {serial}')
            p=int(period)
        else:
            i,tick=expected[j]
            p=(int(i)-1)//14
            arm=continuous or 'A'
            need(r['id']==i and int(r['ms'])==round(tick*1000/30),f'replay pose {serial}')
            need(r['arm']==arm and r['sea']==str(meta['left_sea' if arm=='A' else 'right_sea']) and all(r[k]=='0' for k in 'rep slot frame weather vis'.split()),f'replay settings {serial}')
        lib='hardware' if q=='2' else ('daylight','clear_dusk','hardware','nocturnal')[p]
        need((r['quality'],r['lib'])==(q,lib),f'quality/lib {serial}')
        need(r['pending'] in (s['pending'], ('false','true')[int(s['pending'])]),f'pending mismatch {serial}')
        need(num(r,'encode_ms')*1000+0.051>=num(s,'advance_us') and num(r,'gpu_ms')>0,f'encode bound {serial}')
        need(num(s,'t_ms')+0.0011>=previous_end,f'serial GPU bound {serial}')
        previous_end=num(s,'t_ms')+num(s,'advance_us')/1000+num(r,'gpu_ms')
        result.append(dict(tick30=tick,timing=r,stream=s,stages_vf_ms=stages.get(serial)))
    print(f'protocol consistent {meta["spec"]} rows={len(result)} stage_groups={len(stages)}',file=sys.stderr)
    # Require capture-side shared identity even if all structural checks pass.
    run=meta.get('run_id','')
    need(isinstance(run,str) and re.fullmatch('[A-Za-z0-9_.-]{1,128}',run),'unbound capture: missing run_id')
    need(not stages or stage_runs=={run},'unbound stage capture')
    for item in result:
        r,s=item['timing'],item['stream']
        need(r.get('run_id')==s.get('run_id')==run and r.get('advance_seq')==s['seq'] and s.get('serial')==r['serial'],f'unbound/mismatched frame {r["serial"]}')
    return result

if __name__=='__main__':
    if len(sys.argv)!=2:
        sys.exit('usage: python3 -B join.py CAPTURE_DIRECTORY')
    try:
        rows=check(Path(sys.argv[1]))
    except (OSError,ValueError,KeyError,TypeError,csv.Error,OverflowError) as exc:
        sys.exit(f'REJECT {exc}')
    for item in rows:
        print(json.dumps(item,ensure_ascii=False,allow_nan=False))
