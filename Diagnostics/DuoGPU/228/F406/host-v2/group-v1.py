"""Run one explicit, finite ABBA group. No automatic retries. E1 retains raw invalid data."""
from collect import *
import climate, fixed, flight, statistics
from steady_windows import CUTS
def meter(tag):
    d,=list((P/'device').glob(tag+'-*'))
    m=load(d/'checked.json')
    v=m['proof']
    require(m['mode']=='quick' and v['expected'] and not v['errors'] and v['submitted']==v['completed'] and v['valid']==48,'meter')
    for name,h in v['sha256'].items():require(sha(d/'data'/name)==h,'control data changed')
    tests=rows(d/'data/meter.csv')
    require(len(tests)==12 and all(int(x['valid'])==4 and not int(x['missed_timestamps']) for x in tests),'incomplete')
    return dict(heat=m['heat'],inner=[r['test'] for r in tests if r['drift']=='true'],times={r['test']:float(r['gpu_median_ms']) for r in tests},seal=load(d/'data/checks.json')['seal_after'])
def when(path):
    return datetime.datetime.fromisoformat(load(path)['at']).timestamp()
def timestamp(label,field):
    return when(P/'runs'/label/(field+'.json'))
def recheck(label,x):
    d=P/'runs'/slug(label)/'data'
    e={}
    independent=P/'jobs/E2/independent.py'
    runpy.run_path(str(independent))['audit'](d,e)
    require(e['ok'] and e['sha']==x['sha'] and e['requested']==x['arm'] and not x['warnings'],'cross-check identity')
    require(len(e['cuts'])==len(x['cuts'])==4,'cut grid')
    for a,b in zip(e['cuts'],x['cuts']):
        for k in ['frames','worst','cut_ms','first_min_serial']:require(a[k]==b[k],'E2 '+k)
        for k in ['fps','p95_ms','p99_ms','longest_ms']:require(abs(a[k]-b[k])<0.000001,'E2 '+k)
    require(abs(e['town_gpu_ms']-x['town_gpu'])<0.00001,'E2 town')
    e['analyzer']=sha(independent)
    return e
def metric(k,v):
    ext=statistics.mean((v[0],v[3]))
    interior=statistics.mean(v[1:3])
    return dict(metric=k,values=v,outer=ext,inner=interior,delta=interior-ext,pct=100*(interior/ext-1) if ext else None)
def summarize(group):
    require(len(group)==4 and group[0]['arm']==group[3]['arm'] and group[1]['arm']==group[2]['arm'],'order')
    keys='build period heat battery connection mode'.split()
    issues=[key for key in keys if any(q[key]!=group[0][key] for q in group)]
    require(all(x['mode']=='nora' and not x['warnings'] and len(x['heat'])==len(x['battery'])==1 and max(x['heat'])<2 and min(x['battery'])>0 for x in group),'condition')
    cuts={str(c):{k: metric(k,[x['cuts'][i][k] for x in group]) for k in 'fps p95_ms p99_ms worst longest_ms uploads charged_bytes gpu_p50_ms'.split()} for i,c in enumerate(CUTS)}
    warn=[]
    for k in ('fps','p99_ms','worst'):
        a,b=[x['cuts'][2][k]for x in (group[0],group[3])]
        if not a or abs(b/a-1)>=.10:(issues if k=='fps' else warn).append('drift '+k)
    zones={}
    for k in 'town_gpu town_fps dome_gpu dome_equal east_gpu east_equal'.split():
        v=[q[k] for q in group]
        if None not in v:zones[k]=metric(k,v)
    return dict(cuts=cuts,zones=zones,issues=issues,secondary=warn,valid=not issues,qualified=False)
def lock_group(tag,k,p,arms):
    slug(tag)
    require(k in (4,5,6) and p in (0,1) and len(arms)==4 and arms==arms[::-1] and len(tag)<=38,'bad block')
    build=k+224
    require(build==prov.current(),'build')
    for a in set(arms)|{'A','F'}:
        require(a in ('A','F',*certified(build)['arms']),'unknown treatment')
        if a=='F':continue
        for period in (0,1):
            left=fixed.checked(k,period,'F')
            y=fixed.diff(left,fixed.checked(k,period,a))
            require(y['same'],'image hold')
            if a!='A':require(not y['issues'],'photo conditions differ')
    names=[slug(f'{tag}-{i}-{a}')for i,a in enumerate(arms,1)]
    require(not any((P/'runs'/n).exists() for n in names),'duplicate')
    return dict(tag=tag,build=build,round=k,period=p,arms=arms,names=names,when=now(),runner=sha(Path(__file__)),cert=sha(prov.snap(build)/'audit.json'))
def score_group(tag):
    plan=load(P/'results'/(slug(tag)+'-intent.json'))
    names,arms=plan['names'],plan['arms']
    require(plan['tag']==tag and len(names)==4 and names==[f'{tag}-{i}-{a}'for i,a in enumerate(arms,1)],'label')
    require(plan['cert']==sha(prov.snap(plan['build'])/'audit.json'),'seal')
    xs=[];gaps=[]
    for i,n in enumerate(names):
        r=flight.one(n)
        require(r['build']==plan['build'] and r['arm']==arms[i] and r['period']==plan['period'] and r==load(P/'results'/(n+'.json')),'drift')
        require(recheck(n,r)==load(P/'results'/(n+'-e2.json')),'E2 mismatch')
        if i:
            gap=timestamp(n,'before')-timestamp(names[i-1],'after')
            require(gap>=180,'cooldown')
            gaps.append(gap)
        xs.append(r)
    a=summarize(xs)
    pre,post=meter(tag+'-begin'),meter(tag+'-end')
    require(pre['seal']==post['seal'],'quick parameters')
    warnings=[k for k,v in pre['times'].items() if abs(post['times'][k]-v)>max(.05,.2*v)]
    if any(v['heat']!=xs[0]['heat'][0] for v in (pre,post)):a['secondary'].append('different quick heat')
    a.update(pre=pre,post=post,meter_drift=warnings,gaps=gaps,plan=plan,records=[v['record'] for v in xs])
    out=P/'results'/(tag+'-summary.json')
    if out.exists():require(a==load(out),'changed summary')
    else:put(out,a)
    print('GROUP',tag,arms,a['issues'],a['secondary'],warnings,'t1',a['cuts']['1000']['fps'],'town',a['zones']['town_gpu'],flush=True)
    require(a['valid'],'invalid group')
def run(tag,k,p,arms):
    with (SCOPE/'exclusive.lock').open('r')as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=lock_group(tag,k,p,arms)
        put(P/'results'/(tag+'-intent.json'),plan)
        for idx,name in enumerate(plan['names']):
            prior=max([when(f)for f in (P/'runs').glob('*/after.json') if load(f.parent/'spec.json')['kind']=='nora'],default=0)
            delay=max(0,prior+180.1-time.time())
            print(now(),'rest',round(delay,1),name,flush=True)
            time.sleep(delay)
            if idx==0:climate.temperature(tag+'-begin','quick')
            climate.temperature('pre-'+name)
            capture(name,'nora',arms[idx],p)
            x=flight.one(name)
            e=recheck(name,x)
            put(P/'results'/(name+'.json'),x)
            put(P/'results'/(name+'-e2.json'),e)
        climate.temperature(tag+'-end','quick')
        score_group(tag)
if __name__=='__main__':
    if sys.argv[1]=='replay':score_group(sys.argv[2])
    elif sys.argv[1]=='take':run(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),sys.argv[5:])
    else:raise SystemExit(2)
