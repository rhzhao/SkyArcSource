"""Audit full-frame paired runs and retain invalid blocks. No cross-device extrapolation."""
import csv, json, collections, math, statistics as stat
from run import D,digest
from pathlib import Path
out=D/'metrics'
out.mkdir(exist_ok=True)
def read(f):
    with f.open() as h:return list(csv.DictReader(h))
def save(name,rows):
    if not rows:return
    with (out/name).open('w') as h:
        w=csv.DictWriter(h,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
def group(rows,*keys):
    bins=collections.defaultdict(list)
    for r in rows:bins[tuple(r[k] for k in keys)].append(r)
    return bins
def quant(x,q):
    return sorted(x)[math.ceil(q*len(x))-1]
def med(x):return stat.median(x)
def frames(root):
    rows=read(root/'raw.csv')
    assert all(int(r['serial'])==i+1 and float(r['gpu_ms'])>0 and r['pending']=='false' for i,r in enumerate(rows))
    return rows
samples=[]
pics=[]
stages=[]
for flag in sorted((D/'run').glob('*/ok')):
    root=flag.parent
    info=json.loads((root/'inputs.json').read_text())
    key,mode,quality,ids,*extra=info['spec'].split(':')
    libpath=D/'proof'/{'Both':'M03guard','Terrain':'M03guard','SEA':'AA','M03ctrl':'M03','M03mix':'M03guard'}.get(key,key)
    assert all(digest(libpath/p)==sha for p,sha in info['sources'].items())
    if key in ('M03ctrl','M03half','M03mix'):
        assert info['control']=={p.name:digest(p) for p in (D/'proof/M03').glob('*.metal')}
        assert '211 reference override' in (root/'log').read_text()
    if mode=='stream':continue
    rows=frames(root)
    if mode in ('photo','landing','motion','weather'):
        delta=read(root/'diff.csv')
        assert len(delta)==len(rows)
        bins=group(delta,'id','ms','pair')
        for pair in ['AA','BB','AB','AB2']:
            part=[r for r in delta if r['pair']==pair]
            assert len(part)*4==len(rows)
            total=lambda k:sum(int(r[k]) for r in part)
            worst=max(part,key=lambda r:int(r['peak']))
            pics.append(dict(job=root.name,pair=pair,frames=len(part),changed=sum(int(r['n'])>0 for r in part),pixels=total('n'),gt8=total('gt8'),gt32=total('gt32'),peak=worst['peak'],id=worst['id'],ms=worst['ms'],alpha=total('alpha')))
    elif mode=='stages':
        ref={r['serial']:r for r in rows}
        bins=group(read(root/'stages.csv'),'id','stage','repeat')
        assert all(len(part)==1 and key2[0]==ref[key2[-1]]['id'] for key2,part in bins.items())
        flat=[dict(r,arm=ref[r['repeat']]['arm']) for part in bins.values() for r in part]
        for (i,stage),part in group(flat,'id','stage').items():
            for arm in 'AB':
                p=[r for r in part if r['arm']==arm]
                stages.append(dict(job=root.name,id=i,stage=stage,arm=arm,n=len(p),v=med([float(r['v_ms']) for r in p]) if p else None,f=med([float(r['f_ms']) for r in p]) if p else None))
    elif mode=='time':
        for (i,lib,rep),part in group(rows,'id','lib','rep').items():
            order=['ABBA','BAAB'][int(rep)%2]
            assert len(part)==32 and ''.join(r['arm'] for r in part)==''.join(c*8 for c in order)
            times=[float(r['gpu_ms']) for r in part]
            slots=[med(times[t*8:t*8+8]) for t in range(4)]
            heat=set(r['heat'] for r in part)
            a,b=[med([x for x,c in zip(slots,order) if c==arm]) for arm in 'AB']
            drift=max(abs(slots[x]-slots[y])/min(slots[x],slots[y]) for x,y in ((0,3),(1,2)))
            valid=len(heat)==1 and '-1' not in heat and drift<0.10
            samples.append(dict(job=root.name,id=i,lib=lib,quality=quality,exe=info['binary'][:10],rep=rep,order=order,heat='/'.join(sorted(heat)),a=a,b=b,gain=a-b,drift=drift,valid=int(valid),p95a=quant([x for x,r in zip(times,part) if r['arm']=='A'],.95),p95b=quant([x for x,r in zip(times,part) if r['arm']=='B'],.95),peak=max(int(r['allocated']) for r in part)))
save('blocks.csv',samples)
save('frames.csv',pics)
save('stages.csv',stages)
summary=[]
for (job,i,lib,q,exe),rows in group(samples,'job','id','lib','quality','exe').items():
    ok=[r for r in rows if r['valid']]
    heats=set(r['heat'] for r in ok)
    control='M03ctrl-time-' if job.startswith(('M03half-','M03mix-','M03ctrl-')) else 'AA-time-'
    aa=[r for r in samples if r['job'].startswith(control) and r['valid'] and r['quality']==q and r['lib']==lib and r['exe']==exe and r['id']==i and r['heat'] in heats]
    def enough(rows):return len(rows)>=3 and {r['order'] for r in rows}=={'ABBA','BAAB'}
    noise=max([abs(r['gain']) for r in aa],default=0)
    eligible=ok or rows
    a,b,g,p1,p2=[med([r[k] for r in eligible]) for k in ('a','b','gain','p95a','p95b')]
    verdict='insufficient'
    if job.startswith(control):verdict='control'
    elif len(heats)==1 and enough(ok) and enough(aa):
        verdict='noise'
        if g>max(noise,.03*a,.5) and all(r['gain']>0 for r in ok):
            verdict='tail' if p2-p1>max(noise,.5) else 'check-image'
        elif -g>max(noise,.03*a,.5) and all(r['gain']<0 for r in ok):verdict='regression'
    def fmt(x):return round(x,4)
    summary.append(dict(job=job,id=i,lib=lib,quality=q,exe=exe,n=len(ok),total=len(rows),aa=len(aa),heat='/'.join(heats),A_ms=fmt(a),B_ms=fmt(b),paired_ms=fmt(g),pct=fmt(100*g/a),aa_max=fmt(noise) if aa else '',P95_A=fmt(p1),P95_B=fmt(p2),allocated=max(r['peak'] for r in rows),timing=verdict))
save('timing.csv',summary)
for r in summary:
    if r['timing']!='control':print(r['job'],r['id'],r['n'],r['aa'],r['paired_ms'],r['pct'],r['timing'])
