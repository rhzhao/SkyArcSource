"""Offline validation of complete, unsegmented production binaries.

Use relative display timestamps, not pose time, to find consecutive complete
one-second windows. Keep receipt and warm-up frames in a separate set of rows.
"""
import argparse
from bisect import bisect_right
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median


def digest(p):
    d=hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda:f.read(262144),b''):
            d.update(part)
    return d.hexdigest()


def load(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))


def check(ok, label):
    if not ok:
        raise ValueError(label)


def write(p, rows):
    with p.open('x', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def pct(gaps, q):
    return sorted(gaps)[math.ceil(len(gaps)*q)-1]


def windows(rows):
    # t>=0 applied before calling, except for the explicit raw inclusive pass.
    times=[float(r['present_s']) for r in rows]
    check(times[0]>0 and all(a<b for a,b in zip(times,times[1:])), 'bad present')
    lo=min((bisect_right(times,t+1)-i-1,i) for i,t in enumerate(times) if t+1<=times[-1])
    anchor=times[lo[1]]
    second=rows[lo[1]+1:lo[1]+1+lo[0]]
    tail=rows[lo[1]:lo[1]+1+lo[0]]
    gaps=[1000*(y-x) for x,y in zip(times,times[1:])]
    gend=[float(r['gpu_end_s']) for r in rows]
    check(all(b>a for a,b in zip(gend,gend[1:])), 'bad gpu end')
    gpu=[1000*(y-x) for x,y in zip(gend,gend[1:])]
    return dict(frames=len(rows),fps=1000*len(gaps)/sum(gaps),worst_1s=lo[0],
                pose_start=float(tail[0]['t']),start_s=anchor-times[0],
                worst_stream=sum(int(v['streaming']) for v in second),
                mach_min=min(float(v['mach']) for v in tail),mach_max=max(float(v['mach']) for v in tail),
                p95=pct(gaps,.95),p99=pct(gaps,.99),peak=max(gaps),gt50=sum(g>50 for g in gaps),
                gt100=sum(g>100 for g in gaps),gpu_interval=median(gpu),gpu_p95=pct(gpu,.95),
                enc_p95=pct([float(v['encode_ms']) for v in rows],.95),
                drawable_p95=pct([float(v['drawable_ms']) for v in rows],.95),
                hmin=min(int(v['thermal']) for v in rows),hmax=max(int(v['thermal']) for v in rows),
                peak_mib=max(int(v['allocated_bytes']) for v in rows)/1048576,
                skips=sum(int(v['skips']) for v in rows),miss_display=0,
                city=int(rows[0]['city']),seconds=sum(gaps)/1000),gaps


def aggregate(rows, groups):
    allrows=[]
    for arm in ['measured','including-warmup']:
        src=[r for r in rows if r['window']==arm and r['valid']]
        for subset,sel in [('all',lambda r:True),('city',lambda r:r['city']),
                           ('core',lambda r:(int(r['id'])-1)%14 in (5,6)),
                           ('rise',lambda r:(int(r['id'])-1)%14==2),
                           ('mach',lambda r:int(r['id'])%14==0)]:
            for p in ['*','0','1','2','3']:
                block=[r for r in src if sel(r) and (p=='*' or r['period']==p)]
                if not block:continue
                v=[g for r in block for g in groups[arm,r['id']]]
                slow=min(block,key=lambda r:(r['worst_1s'],-r['p99']))
                allrows.append(dict(window=arm,subset=subset,period=p,n=len(block),fps=1000*len(v)/sum(v),
                    worst_1s=slow['worst_1s'],id=slow['id'],p95=pct(v,.95),p99=pct(v,.99),maxgap=max(v),
                    gt50=sum(g>50 for g in v),gt100=sum(g>100 for g in v),
                    peak_mib=max(r['peak_mib'] for r in block),min_heat=min(r['hmin'] for r in block),
                    max_heat=max(r['hmax'] for r in block),seconds=sum(v)/1000))
    return allrows


def analyze(path,out):
    meta=json.loads((path/'run.json').read_text())
    check(meta['mode'] in ('timing','city'), 'route type')
    raw=path/'data'/'flight.csv'
    ids=meta['ids']
    frames=load(raw)
    ids_wanted=[f'{i:02}' for i in range(1,57) if meta['mode']=='timing' or (i-1)%14 in (5,6)]
    check(ids_wanted==list(dict.fromkeys(r['id'] for r in frames))==ids, 'route')
    check(all((r['status'],r['interrupted'],r['low_power'],r['mist_test'],r['full_mirror'],
               r['quality'],r['fx'],r['rt'],r['w'],r['h'],r['out_w'],r['out_h'])==
              ('4','0','0','0','0','1','1','1','1536','1081','2853','2007') for r in frames),'settings')
    check(all(int(r['period'])==(int(r['id'])-1)//14 for r in frames),'period')
    ref={r['id']:r for r in load(raw.with_name('results.csv'))}
    cases=[]
    groups={}
    for key in ids:
        rows=[r for r in frames if r['id']==key]
        for name,block in [('measured',[r for r in rows if float(r['t'])>=0]),('including-warmup',rows)]:
            base=dict(window=name,id=key,scene=block[0]['scene'],period=block[0]['period'])
            if name!='measured' and any(float(r['present_s'])<=0 for r in block):
                blank={k:None for k in cases[-1]}
                blank.update(**base,valid=False,miss_display=sum(float(r['present_s'])<=0 for r in block))
                cases.append(blank)
                continue
            stats,groups[name,key]=windows(block)
            if name=='measured':
                for col in ('fps','p95','p99','worst_1s'):
                    check(abs(stats[col]-float(ref[key][col]))<.00051,(col,key))
            cases.append(dict(**base,valid=True,**stats))
    grouped=aggregate(cases,groups)
    city=next(r for r in grouped if r['window']=='measured' and r['subset']=='city' and r['period']=='*')
    cityref=next(r for r in load(raw.with_name('results.csv')) if r['id']=='city' and r['period']=='合计')
    check(all(abs(city[k]-float(cityref[k]))<.00051 for k in ('fps','worst_1s','p95','p99')),city)
    out.mkdir(exist_ok=False)
    write(out/'legs.csv',cases)
    write(out/'total.csv',grouped)
    (out/'run.json').write_text(json.dumps(dict(**meta,source=str(raw),hash=digest(raw)),ensure_ascii=False))
    print(meta['build'],meta['mode'],len(ids),'legs',len(frames),'frames','city',city)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('run',type=Path)
    a.add_argument('out',type=Path)
    opt=a.parse_args()
    analyze(opt.run,opt.out)
