"""Audit blind spots in six time windows, without filling missing samples.
Usage: python3 -IB bin_gaps.py timing coverage
Charging the entire command time to a sampling gap would be incorrect. Separate
the replay clock, submission interval, GPU duration and displayed frame spacing.
"""
import csv, json, statistics, argparse, hashlib
from bisect import bisect_left
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

HZ=100_000_000
WINDOWS={'port':618,'dome':860,'lake':1430,'east':1630,'roof':1780,'away':1960}
def expect(v,info):
    if not v: raise ValueError(info)
def read(p):
    with p.open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))
def save(p,rs):
    with p.open('x',encoding='utf-8',newline='') as f:
        if not rs: return
        w=csv.DictWriter(f,fieldnames=list(rs[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rs)
def clock(s):
    d=Decimal(s)*HZ
    expect(d.is_finite() and int(d)==d,'invalid clock')
    return int(d)
def ms(x):return x/100_000
def analyze(root,r):
    prefix={k:r[k] for k in 'run build block stage p q order slot letter candidate arm valid_flight block_issues drift heat_run power_run'.split()}
    rowdir=root/r['frames_path']
    expect(rowdir==root/'frames'/r['run'] and rowdir.resolve().parent==(root/'frames').resolve(),'path')
    f,n=map(read,(rowdir/'flight.csv',rowdir/'nora.csv'))
    expect(len(f)==len(n)==int(r['frames']),'count')
    prior=Counter();formal=Counter();rows=[];last_t=-3*HZ;last_p=0
    for i,(a,b) in enumerate(zip(f,n),1):
        t=clock(a['t'])
        expect(a['t']==b['t'] and i==int(b['serial']) and a['id']==b['id'] and t>=last_t,'clock join')
        last_t=t
        expect(b['aircraft']=='Arc07' and Decimal(b['gear'])==0 and b['shot']=='0','pose')
        (prior if t<0 else formal)[b['throttle']]+=1
        if t<0:continue
        s,g,e,p=map(clock,(b['submit_s'],a['gpu_start_s'],a['gpu_end_s'],a['present_s']))
        expect(a['status']=='4' and 0<s<=g<e<=p and p>last_p and b['present_seen']=='1','clock')
        if int(r['build'])>=221:expect(b['displayed']=='1','screen')
        last_p=p
        rows.append(dict(serial=i,t=t,submit=s,start=g,end=e,present=p,gpu_ms=ms(e-g),scheduled_ms=ms(g-s),residence_ms=ms(p-s),
                         frame=a['id'],encode_ms=a['encode_ms'],wait_ms=a['drawable_ms'],cpu_ms=a['cpu_ms'],
                         in_flight=int(b['in_flight']),uploads=int(b['uploads']),charged=int(b['charged_bytes']),planar=int(b['planar']),
                         heat=a['thermal'],battery=b['battery_state'],x=a['x'],y=a['y'],z=a['z']))
    expect(len(rows)==int(r['all_frames']) and list(map(Decimal,formal))==[Decimal('0.57')],'formal pose')
    meta=dict(**prefix,preroll_n=sum(prior.values()),formal_n=len(rows),
              preroll_throttle=json.dumps(prior,sort_keys=True),formal_throttle=json.dumps(formal,sort_keys=True))
    times=[x['t'] for x in rows];cov=[];gaps=[]
    for key,cs in WINDOWS.items():
        start=cs*1_000_000
        bounds=[start+k*(HZ//10) for k in range(11)]
        cuts=[bisect_left(times,v)for v in bounds]
        actual=[];medians=[];peak=0
        for k,(lo,hi)in enumerate(zip(cuts,cuts[1:])):
            actual.append(hi-lo)
            medians.append(statistics.median(x['gpu_ms'] for x in rows[lo:hi])if lo<hi else None)
            if lo<hi: continue
            expect(0<lo<len(rows),'unbounded gap')
            left=rows[lo-1];right=rows[hi]
            expect(left['t']<bounds[k]<bounds[k+1]<=right['t'] and right['serial']==left['serial']+1,'gap')
            g=dict(**prefix,window=key,bin_zero_based=k,lo_s=bounds[k]/HZ,hi_s=bounds[k+1]/HZ)
            for field in ('t','submit','start','end','present'):
                g[field+'_interval_ms']=ms(right[field]-left[field])
            peak=max(peak,g['t_interval_ms'])
            for label,u in [('before',left),('after',right)]:
                for field,v in u.items():
                    if field in ('t','submit','start','end','present'):
                        g[label+'_'+field+'_s']=f'{Decimal(v)/HZ:.8f}'
                    else:g[label+'_'+field]=v
            # t is sampled at the head of a frame. Include the two earlier submissions
            # to expose work still occupying the three-command queue.
            for j in [2,3,4]:
                u=rows[lo-j]
                g[f'prior{j}_serial']=u['serial']
                g[f'prior{j}_gpu_ms']=u['gpu_ms']
                g[f'prior{j}_present_s']=f"{Decimal(u['present'])/HZ:.8f}"
            g['any_upload_5']=int(any(x['uploads'] for x in rows[lo-4:hi+1]))
            gaps.append(g)
        s=r[key+'_sample_n'];eq=r[key+'_gpu_equal']
        expect(actual==[int(v)for v in s.split('|')],'misreported counts')
        ok=0 not in actual
        expect(ok==bool(eq),'empty bins filled')
        if ok:expect(abs(statistics.median(medians)-float(eq))<1e-6,'median')
        cov.append(dict(**prefix,window=key,samples=sum(actual),counts=s,missing=actual.count(0),
                        missing_indices='|'.join(str(i)for i,c in enumerate(actual)if c==0),usable_bins=ok,
                        equal_ms=eq,crossing_longest_route_gap_ms=peak or ''))
    return cov,gaps,meta
def main(root,dest):
    index=read(root/'runs.csv');c=[];g=[];m=[]
    expect(len(set(x['run']for x in index))==len(index),'duplicate')
    for r in index:
        cov,gaps,meta=analyze(root,r)
        c.extend(cov);g.extend(gaps);m.append(meta)
    expect(sum(x['missing'] for x in c)==len(g),'gap mismatch')
    groups=defaultdict(list);summary=[]
    for x in c:groups[x['block'],x['window']].append(x)
    for (block,key),rs in groups.items():
        out={f:rs[0][f] for f in 'block stage p q build order candidate block_issues drift'.split()}
        points=[x for x in g if x['block']==block and x['window']==key]
        item=dict(**out,window=key,flights=len(rs),complete_rows=sum(x['usable_bins'] for x in rs),
                  missing_bins=len(points),unique_brackets=len(set((x['run'],x['before_serial']) for x in points)),
                  four_complete=len(rs)==4 and not points,affected_slots='|'.join(x['slot']for x in rs if x['missing']),
                  any_upload_5=sum(x['any_upload_5'] for x in points))
        for k in ('t_interval_ms','submit_interval_ms','present_interval_ms','before_gpu_ms','after_gpu_ms','before_wait_ms','after_wait_ms'):
            v=[float(x[k])for x in points]
            for label,func in [('min',min),('median',statistics.median),('max',max)]:
                item[k+'_'+label]=round(func(v),6) if v else ''
        summary.append(item)
    dest.mkdir()
    for name,data in [('coverage',c),('missing-bins',g),('by-block',summary),('throttle',m)]:save(dest/(name+'.csv'),data)
    stats=dict(runs=len(index),formal_frames=sum(x['formal_n']for x in m),windows=len(c),
               incomplete_windows=sum(x['missing']>0 for x in c),empty_bins=len(g),total_bins=10*len(c),
               unique_brackets=len(set((x['run'],x['before_serial'])for x in g)),affected_runs=len(set(x['run']for x in g)),
               empty_by_window=Counter(x['window'] for x in g),empty_by_stage=Counter(x['stage']for x in g))
    print(stats)
    stats['hashes']={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(dest.glob('*.csv'))}
    with (dest/'summary.json').open('x')as fp:json.dump(stats,fp,sort_keys=True,indent=2)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('timing',type=Path);parser.add_argument('out',type=Path)
    args=parser.parse_args()
    main(args.timing,args.out)
