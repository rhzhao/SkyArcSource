#!/usr/bin/env python3
"""Read an isolated q2 28 flight block in chronological order. No launch, writes, or acceptance decision."""
import csv, json, math, statistics, sys
from pathlib import Path

def require(ok, reason):
    if not ok: raise ValueError(reason)

def validate(rows, arm, sea):
    require(len(rows)==420,'28 requires 60 preroll and 360 scored poses per process')
    heat=set()
    for i,row in enumerate(rows):
        fixed=dict(id='28',weather='0',vis='0',lib='hardware',quality='2',rep='0',slot='0',
                   arm=arm,frame='0',serial=str(i+1),ms=str(round((i-60)*1000/30)),sea=sea)
        require(all(row.get(k)==v for k,v in fixed.items()),f'bad arm, pose, or settings at {i+1}')
        require(row['pending'] in ('true','false') and row['skip'] in (('0','1') if sea=='1' else ('0',)),
                f'bad state at {i+1}')
        for key in ('gpu_ms','encode_ms'):
            n=float(row[key])
            require(math.isfinite(n) and (n>0 if key=='gpu_ms' else n>=0),f'bad {key} at {i+1}')
        require(int(row['allocated'])>0 and int(row['heat']) in range(4),'invalid resource or heat')
        heat.add(row['heat'])
    require(len(heat)==1,'thermal change in pass')
    return next(iter(heat))
def q(a,p):
    y=sorted(a)
    rank=p*(len(a)-1)
    i=math.floor(rank)
    return y[i]+(y[math.ceil(rank)]-y[i])*(rank-i)
def summary(values):
    return dict(n=len(values),mean=statistics.fmean(values),p95=q(values,.95),p99=q(values,.99))
def compare(order, sea, passes):
    require(order in ('ABBA','BAAB') and sea in ('00','01','10','11') and len(passes)==4,'order or SEA')
    heats=[validate(r,a,sea['AB'.index(a)]) for a,r in zip(order,passes)]
    require(len(set(heats))==1,'thermal mismatch across passes')
    metrics=[]
    for i,(a,rows) in enumerate(zip(order,passes)):
        gpu=[float(r['gpu_ms']) for r in rows]
        scored=gpu[60:]
        rolls=[math.fsum(scored[x:x+30]) for x in range(331)]
        metrics.append(dict(arm=a,slot=i,preroll=summary(gpu[:60]),entry0=summary(gpu[60:66]),
                            entry1=summary(gpu[66:75]),stable=summary(gpu[75:]),formal=summary(scored),
                            all=summary(gpu),encode_formal=summary([float(r['encode_ms']) for r in rows[60:]]),
                            formal_pending=sum(r['pending']=='true' for r in rows[60:]),
                            formal_skipped=sum(r['skip']=='1' for r in rows[60:]),
                            own_worst_start=rolls.index(max(rolls)),own_worst_sum=max(rolls),sums=rolls))
    def paired(series):
        a,b=(statistics.fmean(v for v,i in zip(series,order) if i==key) for key in 'AB')
        return dict(A=a,B=b,delta_A_minus_B=a-b,drift_first=abs(series[-1]/series[0]-1))
    windows=[dict(start=x,end=x+29,**paired([m['sums'][x] for m in metrics])) for x in range(331)]
    for m in metrics: del m['sums']
    return dict(order=order,sea=sea,heat=heats[0],units='ms, drift_first is a ratio',passes=metrics,
                formal_mean=paired([m['formal']['mean'] for m in metrics]),
                A_selected=max(windows,key=lambda w:w['A']),B_selected=max(windows,key=lambda w:w['B']),
                fixed_windows=windows[234:245],
                status='diagnostic_only_no_identity_or_calibration_gate')
def load(paths):
    require(len(paths)==4 and len({p.resolve() for p in paths})==4,'need four independent files')
    out=[]
    for path in paths:
        require(path.name=='raw.csv','pass raw.csv files')
        for forbidden in ('stream.csv','stages.csv'):
            require(not (path.parent/forbidden).exists(),'instrumented capture')
        with path.open(encoding='utf8',newline='') as f:
            rd=csv.DictReader(f,strict=True)
            require(rd.fieldnames and len(rd.fieldnames)==len(set(rd.fieldnames)),'bad header')
            rows=list(rd)
            require(all(None not in r for r in rows),'ragged csv')
            out.append(rows)
    return out
def test():
    def fake(arm):
        return [dict(id='28',weather='0',vis='0',lib='hardware',quality='2',rep='0',slot='0',
                     arm=arm,frame='0',serial=str(t+61),ms=str(round(t*1000/30)),heat='1',
                     gpu_ms=str(2+int((234 if arm=='A' else 250)<=t<(264 if arm=='A' else 280))),
                     encode_ms='0.2',allocated='10',pending='false',sea=str(int(arm=='B')),skip='0')
                for t in range(-60,360)]
    for order in ('ABBA','BAAB'):
        passes=[fake(a) for a in order]
        r=compare(order,'01',passes)
        require(r['A_selected']['start']==234 and r['B_selected']['start']==250 and
                len(r['fixed_windows'])==11 and r['A_selected']['A']==90 and
                r['A_selected']['B']==74 and r['passes'][0]['formal']['n']==360,'positive fixture')
    for mutation in (dict(ms='-1999'),dict(heat='3'),dict(quality='1'),dict(gpu_ms='nan'),
                     dict(arm='B'),dict(sea='1'),dict(serial='2'),dict(slot='1'),dict(pending='?')):
        rows=fake('A'); rows[0].update(mutation)
        try: validate(rows,'A','0')
        except ValueError: continue
        raise RuntimeError('accepted bad row')
    for data in (fake('A')[:60],list(csv.DictReader((Path(__file__).resolve().parents[2]/
                'run/Checked-motion-2-base/raw.csv').read_text().splitlines()))):
        try: validate(data,'A','0')
        except ValueError: continue
        raise RuntimeError('accepted short or mixed input')
    print('2 synthetic positive orders, 9 mutated rows rejected, 60-row trace and real motion batch rejected')
if __name__=='__main__':
    if sys.argv[1:]==['--test']:test()
    elif len(sys.argv)!=7:sys.exit('usage: paired30.py ABBA|BAAB <SEA bits e.g. 01> <four chronological raw.csv paths>')
    else:
        try: print(json.dumps(compare(sys.argv[1],sys.argv[2],load(list(map(Path,sys.argv[3:])))),indent=2,allow_nan=False))
        except (ValueError,KeyError,TypeError,OSError,csv.Error) as e: sys.exit('REJECT '+str(e))
