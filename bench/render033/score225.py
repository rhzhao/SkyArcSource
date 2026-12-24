"""Read-only timing and noise analysis, keyed by build, resolution, period, heat, power and input."""
from evidence import *
from statistics import median,fmean
import math
M="fps p95_ms p99_ms worst longest_ms gpu_p50_ms".split()
EXTRA='old_town_fps east_fps scene_ms solar_ms gpu_alloc_mib peak_mib end_mib startup_ms'.split()
HIGH={'fps','worst','old_town_fps','east_fps'}
HZ=10**8
def area(d,name,l,h):
    fs=[v for v in d if l*HZ<=v[1]<h*HZ]
    if not fs:return dict(area=name,lo=l,hi=h,frames=0,fps=None)
    gpu_durs=[(x[6]-x[5])/1e5 for x in fs]
    times=[x[2]for x in fs];durs=[(y-x)/1e5 for x,y in zip(times,times[1:])]
    return dict(area=name,lo=l,hi=h,frames=len(fs),gpu_median_ms=median(gpu_durs),
                present_span_s=(times[-1]-times[0])/HZ,uploads=sum(v[3]for v in fs),charged_bytes=sum(v[4]for v in fs),
                fps=(len(fs)-1)*HZ/(times[-1]-times[0])if durs else None,
                p95_ms=na['pct'](durs,.95) if durs else None,p99_ms=na['pct'](durs,.99) if durs else None)
def flat(values):return '|'.join(map(str,values))
def endpoints(path):
    t=sw['ticks'];fl=rows(path/'flight.csv');no=rows(path/'nora.csv')
    fs=[]
    for i,(x,y) in enumerate(zip(fl,no),1):
        s,r,p=t(x['gpu_start_s']),t(x['gpu_end_s']),t(x['present_s'])
        clock=t(x['t'])
        require(x['t']==y['t'] and i==int(y['serial']) and x['status']=='4' and 0<s<r and (p>=r or clock<0),'timing endpoints')
        require(not fs or fs[-1][1]<clock,'nonmonotone flight')
        fs.append((i,clock,p,int(y['uploads']),int(y['charged_bytes']),s,r))
    require(len(fs)==len(fl)==len(no),'stream length')
    return fs
def case(path,check):
    x=load(path);f=x['folder']; d=nr/f
    if check:require(x==validate(f),'cannot reproduce '+f)
    extra_row=extra(x)
    match=re.fullmatch(r'(time([12])([01])-([a-z][a-z0-9]*)-(null|test)-(ABBA|BAAB))-([1-4])([AS])',f)
    require(match is not None,'unnamed timing')
    g,q,p,tag,kind,order,pos,arm=match.groups()
    n=int(pos)
    letter=order[n-1]
    require(int(q)==x['q'] and int(p)==x['p'] and x['arm']==arm==('A' if kind=='null' or letter=='A' else 'S'),'unexpected role')
    meta=load(d/'run.json')
    common=dict(block=g,order=order,kind=kind,tag=tag,position=n,letter=letter,arm=arm,folder=f,run=x['run'],quality=int(q),period=int(p),heat=flat(x['heat']),power=flat(x['battery']),content=x['content'],start=meta['start'])
    fs=endpoints(d/'data')
    require(len(fs)==x['rows'] and len(x['windows'])==4,'sample length')
    segments=[{**common,**area(fs,*sel)}for sel in [('entry',0,.2),('next',.2,.5),('to1s',.5,1),('old_town',7.37,9.6),('east',16.30,17.3),('dome',8.60,9.60),('crest',17.80,18.80),('exit',19.6,20.6)]]
    require(abs(segments[3]['fps']-x['targets']['old_town_fps']['value'])<1e-6,'old town')
    attrs=dict(scene_ms=extra_row['scene_ms'],solar_ms=x.get('construction_ms',0),gpu_alloc_mib=x['alloc']/mib,peak_mib=x['process_peak']/mib,end_mib=x['end_footprint']/mib,startup_ms=x['startup_ms'],old_town_fps=segments[3]['fps'],east_fps=segments[4]['fps'])
    metrics=[{**common,**w,**attrs} for w in x['windows']]
    for a,cut in zip(metrics,sw['CUTS']):
        require(all(a[j]==v for j,v in sw['window'](fs,cut).items()),'truncated window')
    require(metrics[0]['worst']==x['targets']['worst_second_frames']['value'],'full minimum')
    nora=rows(d/'data/nora.csv')
    row={**common,**attrs,'lib':x['lib'],'source':x['sha'],'seal':x['seal'],'lead':x['lead'],'missing':x['missing'],'problems':flat(x['exclude']),'n':x['rows'],'frames':metrics[0]['frames'],'fps':metrics[2]['fps'],'gpu_ms':metrics[2]['gpu_p50_ms'],'p99':metrics[2]['p99_ms'],'worst':metrics[2]['worst'],'sha':x['acquisition'],'pre_roll_zero':sum(v[2]==0 for v in fs),'dt':load(d/'acquisition.json')['at']}
    leading=fs[:x['lead']]
    if any(v[2]<=0 for v in leading if v!=leading[0]):
        if not all(v[2]<=0 for v in leading[:row['pre_roll_zero']]):row['problems']+='non-prefix preroll'
    require(len(nora)==len(fs) and all(r['present_seen']=='1' for r in nora) or x['missing'],'callback')
    return row,metrics,segments
def metering(g):
    controls=[]
    for side in ['pre','post']:
        paths=list((H/'climate').glob(g+'-'+side+'-*/result.json'))
        if not paths:return dict(complete=False,warning=True,meter='incomplete')
        require(len(paths)==1,'duplicated bookend')
        p=paths[0];val=load(p);h=tree(p.parent);del h['result.json']
        require(val['hashes']==h,'meter changed')
        check=val['check']; require(check['expected'] and check['status']=='passed' and check['mode']=='quick' and check['valid']==48,'meter validation')
        raw=load(p.parent/'data/checks.json')
        table=rows(p.parent/'data/meter.csv')
        require(len(table)==12 and raw['valid']==48 and raw['submitted']==raw['completed'] and not raw['errors'] and not raw['live'],'bad calibration')
        stamp=raw['seal_before']
        require(stamp==raw['seal_after'],'meter drifted arm')
        controls.append(dict(heat=val['heat'],stamp=stamp,warning=bool(raw['drift']),values={x['test']:float(x['gpu_median_ms']) for x in table},id=p.parent.name))
    a,s=controls
    require(a['values'].keys()==s['values'].keys() and a['stamp']==s['stamp'],'mixed reference')
    both=set(a['heat']+s['heat'])
    drift=[k for k,x in a['values'].items() if abs(s['values'][k]-x)>max(.05,.2*x)]
    return dict(complete=True,warning=bool(drift or a['warning'] or s['warning'] or len(both)>1),pre_drift=a['warning'],post_drift=s['warning'],meter=flat(drift),meter_heat=flat(sorted(both)),meter_before=a['id'],meter_after=s['id'])
def delta(d,k):
    values=[fmean(x[k]for x in d if x['letter']==arm) for arm in 'AB']
    return *values,(values[1]-values[0])*(1 if k in HIGH else -1)
def run(check=False):
    cases=sorted(outdir.glob('time*.json'))
    collected=[];intervals=[];areas=[];groups=defaultdict(list)
    for f in cases:
        x,m,a=case(f,check)
        collected.append(x);intervals+=m;areas+=a;groups[x['block']].append(x)
    groups_out=[];comparisons=[]
    for g,flights in sorted(groups.items(),key=lambda v:v[1][0]['start']):
        problems=[];r=flights[0]
        if [x['position']for x in flights]!=list(range(1,5)):problems.append('incomplete')
        if any(x['problems'] for x in flights):problems.append('individual')
        if any(x['heat']not in ('0','1')or x['power'] not in ('1','2','3') for x in flights):problems.append('thermal/power')
        for k in ['heat','power','content','lib','quality','period','order','kind']:
            if len(set(x[k]for x in flights))!=1:problems.append(k+' changed')
        if any(len({(x['source'],x['seal'])for x in flights if x['arm']==arm})>1 for arm in 'AS'):problems.append('route')
        drift=abs(flights[-1]['fps']/r['fps']-1) if len(flights)==4 else None
        if drift is not None and drift>=.10:problems.append('endpoint drift')
        control=metering(g)
        if not control['complete']:problems.append('meter incomplete')
        if control.get('meter_heat')!=r['heat']:control['warning']=True
        summary=dict(block=g,kind=r['kind'],order=r['order'],quality=r['quality'],period=r['period'],heat=r['heat'],power=r['power'],content=r['content'],N_flights=len(flights),edge_drift=drift,eligible=not problems,issues=flat(problems),**control)
        groups_out.append(summary)
        if len(flights)!=4:continue
        for cut in sw['CUTS']:
            z=[x for x in intervals if x['cut_ms']==cut and x['block']==g]
            require(len(z)==4,'window count')
            m={**summary,'cut_ms':cut}
            for k in M+EXTRA:
                if any(x[k]==None for x in z):continue
                m['a_'+k],m['b_'+k],m['improve_'+k]=delta(z,k)
            comparisons.append(m)
    cross=[];seg_summary=[]
    def stratum(x):return tuple(x[k]for k in ('quality','period','heat','power','content','cut_ms'))
    for key in sorted({stratum(x)for x in comparisons if x['eligible']}):
        pool=[x for x in comparisons if x['eligible'] and stratum(x)==key]
        tests=[x for x in pool if x['kind']=='test']
        noise=[x for x in pool if x['kind']=='null']
        if not tests:continue
        common=dict(zip(('quality','period','heat','power','content','cut_ms'),key))
        full_noise=len({x['order']for x in noise})==2
        z=dict(**common,tests=len(tests),nulls=len(noise),crossover=len({x['order']for x in tests})==2,noise_orders=full_noise,warning_blocks=sum(x['warning']for x in pool),groups=flat(x['block']for x in pool))
        for k in M+EXTRA:
            if not all('improve_'+k in x for x in pool):continue
            a=fmean(v['a_'+k] for v in tests);b=fmean(v['b_'+k] for v in tests)
            dv=[v['improve_'+k] for v in tests]
            n=max((abs(v['improve_'+k])for v in noise),default=None)
            z.update({'A_'+k:a,'S_'+k:b,'improve_'+k:fmean(dv),'median_'+k:median(dv),'N_'+k:n,'same_sign_'+k:all(v>0 for v in dv)or all(v<0 for v in dv),'over_N_'+k:None if not full_noise else abs(median(dv))>n})
        cross.append(z)
        if key[-1]!=1000:continue
        for area_name in dict.fromkeys(r['area'] for r in areas):
            parts=[x for x in areas if x['area']==area_name and x['block']in [t['block']for t in tests]]
            seg_summary.append({**common,'segment':area_name,**{arm+'_'+k:fmean(x[k]for x in parts if x['arm']==arm)if all(x.get(k)!=None for x in parts if x['arm']==arm)else None for k in ('fps','gpu_median_ms','p99_ms','frames')for arm in 'AS'}})
    return dict(runs=collected,windows=intervals,segments=areas,groups=groups_out,paired=comparisons,overview=cross,regional=seg_summary)
if __name__=='__main__':
    export='export' in sys.argv
    values=run(check=export or 'verify' in sys.argv)
    for r in values['groups']:
        print(r['block'],r['N_flights'],'valid',r['eligible'],r['issues'],'warning',r['warning'])
    for r in values['overview']:
        if r['cut_ms']==1000:print(r['quality'],r['period'],r['tests'],r['nulls'],*(f'{x}={r[x]:.3f}' for x in ['A_fps','S_fps','improve_fps','A_p99_ms','S_p99_ms','A_worst','S_worst']))
    if export:
        for name,tab in values.items():
            require(tab,'no '+name)
            c.output(L/(name+'.csv'),tab)
