#!/usr/bin/env python3
"""Rebuild W03 from the four archived 216 timing runs. No native runtime."""
from pathlib import Path
import csv, math, hashlib, bisect, statistics
J=Path(__file__).resolve().parent
D=J.parents[1]
R=D/'phone216'
c=math.sqrt(1.4*287.05*(288.15-.0065*690))
def speed(t):return 200+20*min(10,max(0,t-1))
def z(t):return 1390-200*t-10*min(10,max(0,t-1))**2-200*max(0,t-11)
def write(name,rows):
    with (J/name).open('w',encoding='utf-8',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def pct(a,p):return sorted(a)[math.ceil(len(a)*p)-1]
def load(path):
    with path.open() as f:return list(csv.DictReader(f))
def summary(group,rows):
    g=[x['gpu_ms'] for x in rows]
    p=[x['gap_ms'] for x in rows if x['gap_ms']!='']
    return dict(run=rows[0]['run'],group=group,n=len(g),line0=rows[0]['line'],line1=rows[-1]['line'],
        t0=rows[0]['t'],t1=rows[-1]['t'],target_n=sum(x['target'] for x in rows),
        stream=sum(int(x['streaming']) for x in rows),gpu_med=statistics.median(g),
        gpu95=pct(g,.95),gpu99=pct(g,.99),gpu_max=max(g),gpu_total=round(sum(g),5),
        gap_n=len(p),gap_med=statistics.median(p),gap95=pct(p,.95),gap99=pct(p,.99),gap_max=max(p),
        present_span_ms=round(1000*(rows[-1]['present_s']-rows[0]['present_s']),5))
inventory=[]; frames=[]; stats=[]; events=[]; windows=[]
for run,tag in enumerate(['124641-dac111','125042-3f5266','125441-1649aa','125841-3c19d4'],1):
    d=R/('timing-216-20261219-'+tag)/'data'
    f=d/'flight.csv'
    raw=load(f)
    rr=[(i,r) for i,r in enumerate(raw,2) if r['id']=='28']
    inventory.append(dict(run=run,path=str(f),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),ids=' '.join(sorted({r['id'] for r in raw})),rows28=len(rr)))
    if not rr:continue
    ref,=[x for x in load(d/'results.csv') if x['id']=='28']
    a=[]
    for i,r in rr:
        assert [int(r[k]) for k in 'period quality rt fx w h out_w out_h status interrupted low_power weather mist_test full_mirror skips thermal'.split()]==[1,1,1,1,1536,1081,2853,2007,4,0,0,0,0,0,0,2]
        assert [float(r[k]) for k in 'x y bank yaw pitch'.split()]==[1850,690,0,4,-16]
        for key in 't present_s gpu_start_s gpu_end_s speed mach z'.split():r[key]=float(r[key])
        t=r['t']; p=r['present_s']
        assert p>0 and r['gpu_end_s']>r['gpu_start_s']>0 and abs(r['mach']-speed(t)/c)<.000052
        # Deduce the tick from actual logged position, with a tolerance for t truncation.
        n=min(range(round(120*t)-1,round(120*t)+2),key=lambda n:abs(z(n/120)-r['z']))
        assert abs(z(n/120)-r['z'])<.002 and abs(speed(n/120)-r['speed'])<.0006 and abs(t-n/120)<.00418
        x=dict(run=run,line=i,index0='' if t<0 else len(a),**r,tick_local=n,tick_s=n/120,mach_tick_est=speed(n/120)/c,
               gpu_ms=round((r['gpu_end_s']-r['gpu_start_s'])*1000,5),
               gap_ms=round((p-a[-1]['present_s'])*1000,5) if a else '',
               overlap_prev_ms=round((a[-1]['gpu_end_s']-r['gpu_start_s'])*1000,5) if a else '',
               target=int(7.8<=t<=9.1),target_tick=int(936<=n<=1092))
        frames.append(x)
        if t>=0:
            assert not a or (a[-1]['line']==i-1 and a[-1]['present_s']<p and a[-1]['t']<t)
            a.append(x)
    T=[x['t'] for x in a]; P=[x['present_s'] for x in a]
    groups={'official':a,'entry0':[x for x in a if x['t']<.2],'entry1':[x for x in a if .2<=x['t']<.5],
            'steady':[x for x in a if x['t']>=.5],'target':[x for x in a if x['target']],
            'outside':[x for x in a if not x['target']],'before':[x for x in a if 6.5<=x['t']<7.8],'after':[x for x in a if 9.1<x['t']<=10.4]}
    for n in [936,972]:
        groups['sim_%d'%n]=[x for x in a if n<=x['tick_local']<n+120]
    full=summary('official',a)
    assert len(a)==int(ref['frames']) and all(round(full[k],3)==float(ref[h]) for k,h in [('gpu95','gpu_p95'),('gap95','p95'),('gap99','p99'),('gap_max','longest')])
    for k,b in groups.items():
        s=summary(k,b)
        if k=='outside':s['present_span_ms']=''
        stats.append(s)
    # (P_i,P_i+1s], then 30 submissions with a preceding anchor for exactly 30 intervals.
    for i,t in enumerate(T):
        if P[i]+1<=P[-1]:
            j=bisect.bisect_right(P,P[i]+1)
            windows.append(dict(anchor_line=a[i]['line'],anchor_t=t,anchor_p=P[i],**summary('wall',a[i+1:j])))
        if i+30<=len(a):
            b=a[i:i+30]
            windows.append(dict(anchor_line='' if i==0 else a[i-1]['line'],anchor_t='' if i==0 else T[i-1],anchor_p='' if i==0 else P[i-1],**summary('30',b)))
        if t+1<=12:
            windows.append(dict(anchor_line=a[i]['line'],anchor_t=t,anchor_p=P[i],**summary('route_s',a[i:bisect.bisect_left(T,t+1)])))
    u=[w for w in windows if w['run']==run and w['group']=='wall']
    low=min(w['n'] for w in u); assert low==int(ref['worst_1s'])
    v=[w for w in windows if w['run']==run and w['group']=='30']
    for label,wb in [('wall_min',[w for w in u if w['n']==low]),('max_gpu_sum30',[max(v,key=lambda w:w['gpu_total'])]),
                     ('max_span29',[max(v,key=lambda w:w['present_span_ms'])]),
                     ('max_gap30',[max(v[1:],key=lambda w:w['present_span_ms']+a[w['line0']-a[0]['line']]['gap_ms'])])]:
        for w in wb:
            b=a[w['line0']-a[0]['line']:w['line1']-a[0]['line']+1]
            s=summary(label,b);s['anchor_t']=w['anchor_t']
            s['gap30_ms']=round(sum(x['gap_ms'] for x in b),5) if len(b)==30 and b[0]['gap_ms']!='' else ''
            events.append(s)
    ticks=[x['tick_local'] for x in a]
    for i,n in enumerate(ticks):
        if n+120<=1440:
            windows.append(dict(anchor_line=a[i]['line'],anchor_t=n/120,anchor_p=P[i],**summary('ticks120',a[i:bisect.bisect_left(ticks,n+120)])))
    for key in ['gpu_ms','gap_ms']:
        arr=[x for x in a if x[key]!='']
        lim=pct([x[key] for x in arr],.99)
        for x in a:x[key+'_p99']=int(x[key]!='' and x[key]>=lim)
    for m in [.989,1]:
        b=next(i for i,x in enumerate(a) if x['mach']>=m)
        for i in [b-1,b]:a[i]['edge'+str(m)]='before' if i<b else 'after'
    print(tag,low,len(a),len(groups['target']),len([w for w in u if w['n']==low]))
for x in frames:
    for k in ['gpu_ms_p99','gap_ms_p99','edge0.989','edge1']:x.setdefault(k,'')
write('inventory.csv',inventory);write('frames.csv',frames);write('statistics.csv',stats)
write('windows.csv',windows);write('selected.csv',events)
write('spikes.csv',[x for x in frames if x['gap_ms_p99'] or x['gpu_ms_p99'] or x['edge1'] or x['edge0.989']])
