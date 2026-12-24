#!/usr/bin/env python3
"""Independent check of the FX14 export against the saved timestamps and row order."""
from decimal import Decimal as Q
from pathlib import Path
import csv
import os
import statistics

J = Path(__file__).resolve().parent
os.environ['TMPDIR'] = str(J)
if not __debug__:
    raise RuntimeError('Run with assertions enabled')


def rows(path):
    with path.open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


def export(name, run):
    return [r for r in rows(J/(name+'.csv')) if r['run']==run]


def gpu(row):
    return (Q(row['gpu_end_s'])-Q(row['gpu_start_s']))*1000


def match(a,b):
    assert abs(Q(a)-Q(b))<=Q('0.0000006'),(a,b)


def worst(values):
    # Independent integer prefix scan at 10 ns precision, no marker split.
    prefix=[0]
    for v in values:
        prefix.append(prefix[-1]+int(v*100000))
    totals=[b-a for a,b in zip(prefix,prefix[30:])]
    return totals.index(max(totals))+61, Q(max(totals))/3000000


def check(run):
    path=J.parents[1]/'phone217'/run/'data'
    f=rows(path/'flight.csv')
    s=rows(path/'stages.csv')
    nora=run.startswith('nora-')
    measured=f if nora else [r for i,r in enumerate(f) if i%9!=0]
    alt=f[1:] if nora else [r for i,r in enumerate(f) if i%9!=8]
    comp=[Q(r['f_ms'])+Q(r['f_start_ms']) for r in s if r['stage']=='Composite']
    main=[Q(r['f_ms']) for r in s if r['stage']=='Survey and flight']
    assert len(comp)==len(main)==len(measured)
    bad=lambda values:sum(abs(gpu(r)-c)>Q('0.002') for r,c in zip(values,comp))
    mistakes=bad(alt)
    assert not bad(measured) and mistakes>len(alt)*.9
    print(run, 'matched',len(measured),'wrong-offset errors',mistakes,'of',len(alt))
    if nora:
        anchors=export('nora_anchors',run)
        assert [r['t'] for r in anchors]==['5.00000','8.80000','14.30000','16.80000']
        assert [int(r['serial']) for r in anchors]==[211,325,490,565]
        for m,values in [('gpu',list(map(gpu,f))),('main_f',main)]:
            start,avg=worst(values[60:])
            z=next(w for w in export('nora_windows',run) if w['scope']=='worst30_'+m)
            assert (int(z['s0']),int(z['s1']))==(start,start+29)
            match(z[m+'_ms_mean'],avg)
            print('  '+m, start, start+29,round(avg,6))
        windows=export('nora_windows',run)
        assert len(windows)==24
        for w in windows:
            i,j=int(w['s0'])-1,int(w['s1'])
            match(w['gpu_ms_mean'],statistics.mean(map(gpu,f[i:j])))
            match(w['main_f_ms_mean'],statistics.mean(main[i:j]))
        assert [int(r['serial']) for r in export('nora_transition',run)]==list(range(490,566))
        assert [int(r['serial']) for r in export('nora_near30',run)]==[
            k for a in (211,325,490,565) for k in range(a-15,a+15)]
        assert [Q(r['gpu_ms']) for r in export('nora_top30_gpu',run)]==sorted(map(gpu,f[60:]),reverse=True)[:30]
        assert len(export('nora_rolling30',run))==661
    else:
        for i,r in enumerate(export('fixed',run)):
            assert f[i*9]['id']==r['id']
            match(r['gpu_ms_p50'],statistics.median(map(gpu,f[i*9+1:i*9+9])))
            match(r['main_f_ms_p50'],statistics.median(main[i*8:i*8+8]))


if __name__=='__main__':
    audit=rows(J/'audit.csv')
    assert len(audit)==4
    for r in audit:
        check(r['run'])
    print('PASS: independent end-time, off-by-one, medians, anchors, windows and peaks')
