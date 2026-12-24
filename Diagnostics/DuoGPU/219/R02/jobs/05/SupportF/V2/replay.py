"""Sealed summaries only. Never resolve a raw, source or run path from a CSV."""
from pathlib import Path
from decimal import Decimal
from collections import defaultdict
import csv
import hashlib
import json
import subprocess
import patch

D=patch.D
W=patch.HERE
PROOF=D/'packages/dev221c/proof'
F=D/'reviews/R2/F1/input/F1'
M=D/'reviews/measure'
SCREEN=D/'rolls/screen1'
ENTRY=D/'rolls/entry1'
MIN=65*65*44+4
HZ=10**8

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))

def write(path, records):
    with path.open('w', newline='') as f:
        writer=csv.DictWriter(f,fieldnames=records[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)

def pinned():
    for line in (W/'parents.sha256').read_text().splitlines():
        h,n=line.split('  ',1)
        assert sha(D/n)==h,n
    frozen=F.parent.parent/'input.sha256'
    assert sha(frozen)=='d5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
    manifest={n:h for h,n in (v.split('  ',1) for v in frozen.read_text().splitlines())}
    assert sha(F/'patch.py')==manifest['F1/patch.py']
    valid=json.loads((PROOF/'valid.json').read_text())
    assert (valid['build'],valid['tag'])==(221,'dev221c')
    lock=sha(PROOF/'valid.json')
    libs={}
    for r in rows(M/'assist-221.csv'):
        mode,arm,name=r['mode'],r['arm'],r['library']
        assert arm==dict(off='A',on='F',split='FS')[mode]
        assert name in ('hardware','daylight','clear_dusk','nocturnal','night')
        assert (r['owner'],r['edition'],r['build'],r['package'])==('F1','R2','221',lock)
        relative=f'{mode}/{name}.metal'
        parent=F/relative
        base=D/'baseline/A1' if mode=='off' else PROOF/'src/graphics/src/apple/bench219'/arm
        assert str(parent)==r['source']
        assert manifest['F1/'+relative]==sha(parent)==r['sha256']==sha(base/(name+'.metal'))
        assert (arm,name) not in libs
        libs[arm,name]=r['sha256']
    assert len(libs)==15
    print('F1 R2',sha(frozen),'dev221c',lock,'15/15 matching A/FS/F libraries')
    screen=json.loads((SCREEN/'verify.json').read_text())
    entry=json.loads((ENTRY/'verify.json').read_text())
    for d,table,files in [(SCREEN,screen['results'],['runs.csv','worst.csv']),
                          (ENTRY,entry['outputs'],['windows.csv','medians.csv'])]:
        for name in files:
            assert sha(d/name)==table[name]
    assert entry['stage']=='noise' and entry['build']==221
    blocks={f'ns{i}':entry['inputs'][f'frames/b221/timed/ns{i}'] for i in range(1,5)}
    assert all(dict(screen['blocks'])[k]==v for k,v in blocks.items())
    return lock,libs,blocks

def tick(x):
    v=Decimal(x)*HZ
    assert v==v.to_integral_value()
    return int(v)

def totals(seq):
    return len(seq),sum(v[2] for v in seq),sum(v[3] for v in seq)

def match(seq,row):
    assert totals(seq)==tuple(int(row[k]) for k in ['n','uploads','charged'])
    assert [r[0] for r in seq]==list(range(int(row['first']),int(row['last'])+1))
    assert (seq[0][1],seq[-1][1])==(tick(row['start']),tick(row['end']))
    assert all(r[2] in (1,2) and MIN*r[2]<=r[3]<=112*1024**2 and r[3]%4==0 for r in seq)
    assert all(a[1]<b[1] for a,b in zip(seq,seq[1:]))
    assert row['n']==row['upload_frames']==row['planar']==row['three']==row['overlap_n']==row['stream']
    assert row['idle_n']=='0'

def reconstruct(r,windows,raw):
    # score.py counts displays in (start_tick, start_tick + HZ].
    opened=int(r['all_start_tick'])
    worst=[]
    last=opened
    for x in raw:
        assert int(x['window_open_tick'])==opened and last<int(x['show'])<=opened+HZ
        assert tuple(x[k] for k in ['heat','power','low_power','planar','inflight'])==('2','3','0','1','3')
        last=int(x['show'])
        worst.append((int(x['serial']),int(x['t']),int(x['uploads']),int(x['bytes']),'screen1/worst'))
    match(worst,windows['worst'])
    assert int(r['all_worst'])==len(worst)
    assert int(r['all_first'])+1==worst[0][0] and int(r['all_last'])==worst[-1][0]
    # Exactly one missing serial. Never spread a residual over several frames.
    op=windows['opening']
    common=[v for v in worst if 0<=v[1]<HZ]
    first=int(op['first'])
    assert first==int(r['all_first'])==int(r['preroll_frames'])+1
    assert [v[0] for v in common]==list(range(first+1,int(op['last'])+1))
    assert tick(op['first_clock'])==tick(op['start'])==tick(r['all_start'])
    _,n,b=totals(common)
    opening=[(first,tick(op['start']),int(op['uploads'])-n,int(op['charged'])-b,'entry1/opening residual')]+common
    match(opening,op)
    for key,lo,hi in [('entry',0,HZ//5),('settle',HZ//5,HZ//2)]:
        sub=[v for v in opening if lo<=v[1]<hi]
        match(sub,windows[key])
        assert totals(sub)==tuple(int(r[key+'_'+k]) for k in ('frames','uploads','upload_bytes'))
    return opening,worst

def replay(out,tool):
    lock,libs,blocks=pinned()
    runs={}
    for r in rows(SCREEN/'runs.csv'):
        if r['block'] not in blocks:continue
        assert r['block_sha']==blocks[r['block']]
        assert r['lock']==lock and r['build']=='221' and r['stage']=='noise'
        assert r['arm']==r['candidate']==r['origin']=='A' and r['q']=='1'
        assert r['dimensions']=='1536|1081|2853|2007'
        assert r['heat_run']=='2' and r['power_run']=='3' and r['valid_flight']=='True'
        assert not r['issues'] and r['missing_callbacks']=='0'
        assert r['p'] in ('0','1') and int(r['library'])==2+int(r['p'])
        assert r['lib_sha']==libs['A',('daylight','clear_dusk')[int(r['p'])]]
        assert r['run'] not in runs
        runs[r['run']]=r
    assert len(runs)==16 and len({(r['block'],r['slot']) for r in runs.values()})==16
    windows=defaultdict(dict)
    for w in rows(ENTRY/'windows.csv'):
        run=w['run']
        r=runs[run]
        assert (w['build'],w['period'],w['q'],w['group'],w['slot'],w['heat'])==('221',r['p'],'1',r['block'],r['slot'],'2')
        assert w['window'] not in windows[run]
        windows[run][w['window']]=w
    assert set(windows)==set(runs) and all(len(v)==15 for v in windows.values())
    raw=defaultdict(list)
    for row in rows(SCREEN/'worst.csv'):
        if row['run'] in runs:raw[row['run']].append(row)
    per_run=[]
    detail=[]
    args=[]
    for run,r in runs.items():
        ws=windows[run]
        opening,worst=reconstruct(r,ws,raw[run])
        for key,seq in [('opening',opening),('worst',worst)]:
            series=[]
            for i,(serial,t,n,b,source) in enumerate(seq):
                tail=i+1==len(seq)
                m,c=seq[i+1][2:4] if not tail else (None,None)
                if not tail:args.append(f'{n} {b} {m} {c}')
                x=0 if tail or n!=2 or m>1 else min(b-MIN,b-c-4)
                if x<MIN:x=0
                row=dict(period=r['p'],run=run,window=key,serial=serial,clock_tick=t,source=source,
                         uploads=n,charged=b,next_uploads=m,next_charged=c,tail_ceiling=x,certified=0)
                detail.append(row)
                series.append(row)
            highest=max(x['charged'] for x in series)
            fixed=max(x['charged'] for x in series if not x['tail_ceiling'])
            # Individual improving transitions are 2->1, hence disjoint.
            assert all(not (a['tail_ceiling'] and b['tail_ceiling']) for a,b in zip(series,series[1:]))
            per_run.append(dict(period=r['p'],block=r['block'],slot=r['slot'],run=run,drift=r['drift'],
                window=key,frames=len(seq),uploads=totals(seq)[1],charged=totals(seq)[2],
                double=sum(v[2]==2 for v in seq),single=sum(v[2]==1 for v in seq),
                pair_opportunities=sum(x['tail_ceiling']>0 for x in series),
                movable_ceiling=sum(x['tail_ceiling'] for x in series),original_peak=highest,
                immovable_peak=fixed,certified=0))
    result=subprocess.run([tool],input='\n'.join(args)+'\n',text=True,capture_output=True,check=True)
    assert list(map(int,result.stdout.splitlines()))==[x['tail_ceiling'] for x in detail if x['next_uploads'] is not None]
    assert len(detail)==289 and len(args)==257
    write(out/'rows.csv',detail)
    write(out/'pairs.csv',per_run)
    summary=[]
    med={(x['period'],x['window']):x for x in rows(ENTRY/'medians.csv')}
    for p in ('1','0'):
        for key in ('dome','entry','settle','opening','worst','second','port','east','all','preroll'):
            group=[v[key] for v in windows.values() if v[key]['period']==p]
            assert len(group)==8
            def total(k):return sum(int(v[k]) for v in group)
            for k in ('n','upload_frames','charged','planar','three','stream','idle_n'):
                assert total(k)==int(med[p,key][k])
            pairs=[a for a in per_run if a['period']==p and a['window']==key]
            row=dict(period=p,window=key,runs=8,frames=total('n'),positive_frames=total('upload_frames'),
                uploads=total('uploads'),charged=total('charged'),double=None,single=None,
                opportunities=None,movable_ceiling=None,peak_unchanged_runs=None,certified=0)
            if pairs:
                assert len(pairs)==8
                row.update(double=sum(a['double'] for a in pairs),single=sum(a['single'] for a in pairs),
                    opportunities=sum(a['pair_opportunities'] for a in pairs),
                    movable_ceiling=sum(a['movable_ceiling'] for a in pairs),
                    peak_unchanged_runs=sum(a['original_peak']==a['immovable_peak'] for a in pairs))
            summary.append(row)
    write(out/'windows.csv',summary)
    print('16 A controls, 143 worst rows, 146 opening rows including 16 single residuals, 257 adjacent pairs, Rust/Python equal')
    print('All rows anonymous: certified shifted uploads = 0. Counts are NOT timing evidence.')
