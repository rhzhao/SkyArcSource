"""N04. Read archived Mac CSVs, never patch or run the renderer. Python 3.9+."""
import ast, csv, hashlib, json, math, sys
from collections import defaultdict,Counter
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
K=Path(__file__).resolve().parent.parent
out=D/'jobs/N04'/sys.argv[1]
assert out.resolve().parent==D/'jobs/N04'
out.mkdir()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def put(name,rows):
    with (out/(name+'.csv')).open('x',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def ids(x):return set(map(int,filter(None,x.split(';'))))
def vec(r,s):return tuple(float(r[s+c]) for c in 'xyz')
def sub(x,y):return tuple(a-b for a,b in zip(x,y))
def unit(x):return tuple(a/math.hypot(*x) for a in x)
def dot(x,y):return sum(a*b for a,b in zip(x,y))
def cross(x,y):
    a,b,c=x;d,e,f=y
    return b*f-c*e,c*d-a*f,a*e-b*d
def pct(xs,q):return round(sorted(xs)[math.ceil(len(xs)*q)-1],4) if xs else ''
def stats(xs):
    return [round(min(xs),4),pct(xs,.5),pct(xs,.95),round(max(xs),4)] if xs else []
def source():
    # Parse literal edits only, no module import or copy mutation.
    tree=ast.parse((K/'TILE04/patch.py').read_text())
    v={}
    for n in tree.body:
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):
            name=n.targets[0].id
            if isinstance(n.value,ast.Constant):v[name]=n.value.value
            if name=='EDITS':
                files={}
                for el in n.value.elts:
                    a,b,c=el.elts; rel=v[a.id]
                    s=files.get(rel,(D/'template'/rel).read_text());o=ast.literal_eval(b)
                    assert s.count(o)==1
                    files[rel]=s.replace(o,ast.literal_eval(c))
    files[v['MODULE']]=(K/'TILE04/tile04.rs').read_text()
    assert len(files)==5 and all((D/'tile'/p).read_text()==s for p,s in files.items())
    return {p:sha(D/'tile'/p) for p in files}
meta={'source':source()}
checks=[];retries=[];ahead_summary=[];shadow=[];summary=[]
runs=sorted((D/'nora').glob('A-[01]-1-stream-tile*_[0-3]'))
assert len(runs)==16
ref=D/'nora/A-1-1-stream-tile30_1'
fr=read(ref/'tile04_frames.csv')
static=read(ref/'tile04_static.csv')
land={int(t['id']):(vec(t,'c'),float(t['radius'])) for t in static if t['kind']=='terrain'}
city=[(int(t['page']),int(t['id']),vec(t,'c'),float(t['radius']),float(t['reach'])) for t in static if t['kind']=='city']
# Deproject the chase camera from logged eye and focus. Compare with CPU counters.
horizon=[];geometry=[]
for i,r in enumerate(fr):
    p,v,eye=[vec(r,a) for a in ('p','v','e')]
    speed=math.hypot(*v); delta=1.15*min(430,speed)
    future=tuple(a+b*delta/speed for a,b in zip(p,v))
    # Reconstruct from yaw/pitch, not the difference of two rounded world positions.
    knots=[-2,5,8.8,11.1,14.3,16.8,18.3,21]
    t=(i-60)/30
    n=next(j for j in range(7) if t<=knots[j+1])
    u=(t-knots[n])/(knots[n+1]-knots[n])
    def angle(a):return math.radians(a[n]+(a[n+1]-a[n])*u**3*(10+u*(-15+6*u)))
    yaw=math.atan2(v[0],-v[2])+angle([0,-3.2,2.15,1,1.5,2.25,0,0])
    pitch=angle([14,15.8,13.6,12,10.65,7.8,-1,-1])
    forward=(math.sin(yaw)*math.cos(pitch),-math.sin(pitch),-math.cos(yaw)*math.cos(pitch))
    assert math.dist(sub(p,eye),tuple(x*30.5 for x in forward))<.001
    right=unit(cross(forward,(0,1,0))); up=cross(right,forward)
    sy=math.tan(math.radians(19.5))
    planes=[unit(tuple(a*sc+sign*b for a,b in zip(forward,axis))) for axis,sc in ((right,sy*1536/1081),(up,sy)) for sign in (1,-1)]
    def inside(c,radius):
        x,y,z=sub(c,eye)
        return all(a*x+b*y+d*z>=-radius for a,b,d in planes)
    vis=[t for t in city if inside(t[2],t[3])]
    draw=[t for t in vis if math.dist(eye,t[2])<=t[3]+t[4]]
    centers=Counter()
    for page,tid,c,rad,reach in draw:
        zkey=math.floor(c[2]/1024);xkey=math.floor(c[0]/1024)
        for xx in ([xkey,xkey-1] if c[0]%1024==0 else [xkey]):
            for zz in ([zkey,zkey-1] if c[2]%1024==0 else [zkey]):
                centers[(xx,zz,page>0)]+=1
    near={k:(math.dist(c,p),math.dist(c,future)) for k,(c,_) in land.items() if math.dist(c,p)<=7400}
    need={k for k,(d,a) in near.items() if d<6400 and inside(*land[k])}
    foliage={k for k,(c,rad) in land.items() if math.dist(c,eye)<=rad+1250}
    assert need==ids(r['need_ids']) and len(foliage)==int(r['fol_need']),i
    if (len(vis),len(draw))!=(int(r['city_vis']),int(r['city_drawn'])):
        boundary=sorted((abs(min(dot(n,sub(c,eye)) for n in planes)+rad),page,tid,c) for page,tid,c,rad,reach in city)
        assert boundary[0][0]<.002<boundary[1][0] and len(draw)+1==int(r['city_drawn']) and len(vis)+1==int(r['city_vis'])
        meta.setdefault('boundary',[]).append([i-60,boundary[:2],len(draw),int(r['city_drawn'])])
    raw={k for k,(d,a) in near.items() if d<6750 or a<6850}
    boosted={k for k in raw if near[k][1]<.83*near[k][0]}
    extra={k for k in raw if near[k][0]>=6750}
    drift={k for k in raw if near[k][0]>=6850}
    error=None
    if i+35<len(fr):
        actual=tuple((a+b)/2 for a,b in zip(vec(fr[i+34],'p'),vec(fr[i+35],'p')))
        error=math.dist(actual,future)
    geometry.append((near,need,foliage,centers,raw,extra,drift,boosted))
    horizon.append(dict(frame=i-60,speed=speed,delta=delta,error=error,raw=len(raw),past_near=len(extra),past_zero=len(drift),boosted=len(boosted),city=len(draw),district=sum(t[0]>0 for t in draw)))
put('path',horizon)
meas=horizon[60:]
meta['path']={k:stats([r[k] for r in meas if r[k]!=None]) for k in meas[0]}
meta['path']['error_n']=sum(r['error']!=None for r in meas)
meta['static']=[len(land),len(city),sum(t[0]>0 for t in city)]
print(meta['path'],flush=True)
windows=[('all',-60,630),('lead',-60,0),('flight',0,630),('0-.2',0,6),('.2-.5',6,15),('.5+',15,630),('rail',186,216),('dome',258,288),('lake',429,459),('east',489,519),('over',534,564),('exit',564,630)]
runsum=[];roll=[];uploads=[];misslog=[];eps=[];obs=[];pred=[];registry=[];full=[]
refmeta=json.loads((ref/'run.json').read_text())
for run in runs:
    name=run.name;period=int(name[2]);pace='free' if 'free' in name else '30'
    on=int(name[-1]) in (1,2)
    m=json.loads((run/'run.json').read_text())
    assert all(m[k]==refmeta[k] for k in ('aircraft','exe','route','libs','sea','exe_name'))
    assert (run/'ok').exists() and (('TILE04_OUT' in m['options'])==on) and m['options'].get('TILE04_PACE_HZ','free')==pace
    assert 'hardware RT' in (run/'log').read_text() and '1536x1081' in (run/'log').read_text()
    raw=read(run/'raw.csv'); stream=read(run/'stream.csv')
    assert len(raw)==len(stream)==690
    assert all(int(a['frame'])==i-60 and a['period']==str(period) and a['quality']=='1' and a['pending']==b['pending'] and int(b['seq'])==i and b['steps']=='1' and b['settle']==b['stopped']=='0' and vec(a,'')==vec(fr[i],'p') and vec(a,'c')==vec(fr[i],'e') for i,(a,b) in enumerate(zip(raw,stream)))
    registry.extend(dict(run=name,file=p.name,sha256=sha(p)) for p in sorted(run.iterdir()) if p.is_file())
    for win,start,end in windows:
        ss=stream[start+60:end+60];rr=raw[start+60:end+60]
        def tot(k):return sum(int(a[k]) for a in ss)
        runsum.append(dict(run=name,on=int(on),window=win,n=len(ss),heat=dict(Counter(a['heat'] for a in rr)),wall_step=round((float(ss[-1]['t_ms'])-float(ss[0]['t_ms']))/(len(ss)-1),4),pending=tot('pending'),requests=tot('requested'),full=tot('queue_full'),stale=tot('stale'),skip=tot('upload_skipped'),up=tot('uploads'),resident_uploaded=tot('upload_resident_bytes'),charge_uploaded=tot('upload_charged_bytes'),gen_ms=round(sum(float(a['gen_worker_us']) for a in ss)/1000,3),up_ms=round(sum(float(a['upload_us']) for a in ss)/1000,3),active_max=max(int(a['active']) for a in ss),charge_peak=max(int(a['charged_bytes']) for a in ss),allocated_peak=max(int(a['allocated']) for a in rr),cpu_p50=pct([float(a['encode_ms']) for a in rr],.5),gpu_p50=pct([float(a['gpu_ms']) for a in rr],.5)))
    if not on:continue
    assert sha(run/'tile04_static.csv')==sha(ref/'tile04_static.csv')
    folder=D/'jobs/TILE04'/('observe'+pace+'_'+str(period))
    orig=next(x for x in json.loads((folder/'summary.json').read_text())['runs'] if x['name']==name)
    of=[r for r in read(folder/'frames.csv') if r['run']==name]
    oe=[r for r in read(folder/'episodes.csv') if r['run']==name]
    ou=[r for r in read(folder/'uploads.csv') if r['run']==name]
    rr=read(run/'tile04_frames.csv')
    assert len(rr)==len(of)==690
    events=defaultdict(list);gen={};job={};active={};cost={};wanted={};plans=[];lastneed=set();episodes={};rows=[];us=[];fut=[]
    skipped_before={};failures=[];generation=defaultdict(list);requests=Counter();units=Counter()
    for e in read(run/'tile04_events.csv'):
        if e['event']=='gen_done':generation[int(e['id'])].append(float(e['t_ms']))
        events[int(e['adv'])].append((e['event'],int(e['id']),e['info'],int(e['bytes']),float(e['t_ms']),float(e['dur_us'])))
    for i,(r,b,o) in enumerate(zip(rr,stream,of)):
        frame=i-60
        assert i==int(r['adv'])==int(r['frame_seq'])==int(o['adv']) and all(vec(r,s)==vec(fr[i],s) for s in 'pve')
        near,need,fol,centers,base,extra,drift,boosted=geometry[i]
        cand=base|{k for k in active if k in near and near[k][0]<7210}
        order=sorted(cand,key=lambda k:min(near[k][0],near[k][1]+.17*near[k][0]))
        budget=int(r['limit']);allowed=[];denied={}
        for k in order:
            if k in cost:
                if cost[k]>budget:
                    denied[k]=budget;continue
                assert cost[k]>0
                budget-=cost[k]
            allowed.append(k)
        assert len(allowed)<=168 and int(r['limit'])==117440512
        # Local ablations only. Keep the recorded previous active set and costs.
        def choose(keys):
            left=int(r['limit']);answer=[]
            for k in keys:
                if k in cost:
                    if not 0<cost[k]<=left:continue
                    left-=cost[k]
                answer.append(k)
            return answer[:168]
        by_distance=choose(sorted(cand,key=lambda k:near[k][0]))
        no_drift=choose(sorted([k for k in near if near[k][0]<6850 or (k in active and near[k][0]<7210)],key=lambda k:near[k][0]))
        planned=set(allowed);skipped=set();sent=set();stale=set();added=set()
        for typ,k,info,size,t,dur in events[i]:
            if typ=='want_in':
                wanted[k]=i
                if k in extra:
                    entry=dict(run=name,id=k,frame=frame,past_zero=int(k in drift),extra_only=int(k not in active),dist=near[k][0],ahead=near[k][1],request=0,upload=0,skip=0,stale=0,end=630,first_need=None)
                    fut.append(entry)
                    assert 'a' in info and 'n' not in info
            elif typ=='want_out':del wanted[k]
            elif typ=='gen_done':pass
            elif typ=='request':
                assert k not in job
                gen[k]=generation[k][requests[k]] if len(generation[k])>requests[k] else math.inf
                requests[k]+=1
                job[k]=(i,t);sent.add(k)
            elif typ=='complete':
                start,when=job.pop(k)
                assert gen[k]<=t
                if gen[k]<when:units['reverse']+=1
                assert (info=='kept')==(k in planned)
                if info=='stale':stale.add(k)
                else:cost[k]=size
            elif typ=='skip':
                assert info=='budget' and cost[k]==size
                skipped.add(k)
                fail=dict(run=name,id=k,frame=frame,charged=size,gen_us=dur,uploaded=None,used=None)
                fail['gen_us']=next(d for ev,x,_,_,_,d in events[i] if x==k and ev=='complete')
                failures.append(fail);skipped_before[k]=fail
            elif typ=='upload':
                u=dict(run=name,id=k,frame=frame,request=start-60,latency=round(t-when,3),charged=size,resident=int(info),tree_instances=(size-int(info))//16,main=0,fol_range=0,fol_tree=0,evict=None)
                assert (size-int(info))%16==0
                if k in skipped_before:
                    q=skipped_before.pop(k)
                    assert q['charged']==size
                    q['uploaded']=frame
                us.append(u);active[k]=u;added.add(k)
            elif typ=='evict':active.pop(k)['evict']=frame
            else:assert typ in ('queue_full','resident')
        assert planned==set(wanted),(name,frame,planned^set(wanted))
        assert len(active)==int(r['active'])==int(b['active']) and len(job)==int(r['jobs'])==int(b['jobs_in_flight'])
        assert sum(cost[k] for k in active)==int(r['bytes'])==int(b['charged_bytes'])
        assert int(bool(job or planned-active.keys()))==int(r['pending'])==int(b['pending'])
        assert (len(added),len(stale),len(skipped),len(sent))==tuple(int(b[x]) for x in ('uploads','stale','upload_skipped','requested'))
        miss=need-active.keys()
        assert miss==ids(r['miss_ids'])==ids(o['miss']) and need==ids(o['need'])==ids(r['need_ids'])
        assert len(need)-len(miss)==int(r['fine_drawn'])==int(r['fine'])
        assert len(fol-active.keys())==int(r['fol_miss'])
        fnv=0xcbf29ce484222325
        for k in sorted(active):
            for octet in k.to_bytes(8,'little'):fnv=((fnv^octet)*0x100000001b3)&0xffffffffffffffff
        assert f'{fnv:016x}'==r['active_hash']==o['active_hash']
        for k in need & active.keys():active[k]['main']+=1
        for k in fol & active.keys():
            active[k]['fol_range']+=1
            if active[k]['tree_instances']>0:active[k]['fol_tree']+=1
        for a in fut:
            if a['end']!=630:continue
            k=a['id']
            if k not in planned:a['end']=frame
            if k in sent:a['request']+=1
            if k in added:a['upload']+=1
            if k in stale:a['stale']+=1
            if k in skipped:a['skip']+=1
        c=Counter();under=set();distances=[]
        for k in sorted(miss):
            if k not in planned:
                assert k in denied
                cause='budget'
            elif k in skipped:cause='skip'
            elif k in job:
                cause='done' if gen[k]<=float(r['t_ms']) else 'work'
            else:
                assert b['queue_full']=='1'
                cause='blocked'
            d=near[k][0];distances.append(d)
            c[cause]+=1
            if k in job:c['inflight']+=1
            cx,_,cz=land[k][0]
            n0,n1=[centers[(math.floor(cx/1024),math.floor(cz/1024),district)] for district in [False,True]]
            c['p0']+=n0;c['district']+=n1
            if n0+n1:under.add(k)
            misslog.append(dict(run=name,frame=frame,id=k,cause=cause,distance=round(d,2),planned=int(k in planned),request=job[k][0]-60 if k in job else '',charge=cost.get(k,''),budget_left_at_id=denied.get(k,''),page0=n0,district=n1))
            if k not in lastneed:episodes[k]=dict(run=name,id=k,start=frame,initial=cause,ready=None,end=frame,previous_plan=int(any(k in x for x in plans)),active_plan=int(k in planned),previous_extra=int(any(a['id']==k for a in fut)),budget=0,done=0,work=0,blocked=0,skip=0)
            episodes[k][cause]+=1
        assert under==ids(r['bldg_miss_ids']) and c['p0']+c['district']==int(r['bldg_on_miss']),(name,frame,c,r['bldg_on_miss'])
        assert (c['inflight'],c['skip']+c['blocked'],c['budget'])==tuple(int(r[x]) for x in ('miss_inflight','miss_queued','miss_unplanned'))
        for k in need:
            if k not in episodes:episodes[k]=dict(run=name,id=k,start=frame,initial='hit',ready=frame,end=frame)
            episodes[k]['end']=frame
            if k in active and episodes[k]['ready'] is None:episodes[k]['ready']=frame
        for k in lastneed-need:eps.append(episodes.pop(k))
        lastneed=need;plans.append(planned)
        rows.append(dict(run=name,frame=frame,rank_order_diff=int(by_distance!=allowed),rank_set_diff=int(set(by_distance)!=planned),no_drift_diff=int(set(no_drift)!=planned),no_drift_need_diff=int((set(no_drift)^planned)&need!=set()),pending=int(b['pending']),need=len(need),miss=len(miss),budget=c['budget'],inflight=c['inflight'],work=c['work'],done=c['done'],blocked=c['blocked'],skip=c['skip'],offplan_jobs=len((miss-planned)&job.keys()),fol=int(r['fol_miss']),city=int(r['city_drawn']),district=horizon[i]['district'],p0_under=c['p0'],district_under=c['district'],dmin=min(distances,default=None),dmax=max(distances,default=None),plan=len(planned),extra=len(planned&extra),drift=len(planned&drift),boosted=len(planned&boosted),charged=int(r['bytes']),active_hash=r['active_hash']))
    eps.extend(episodes.values());full.extend(rows)
    for a in fut:
        a['first_need']=next((j-60 for j in range(a['frame']+60,690) if a['id'] in geometry[j][1]),None)
    pred.extend(fut)
    for u,v in zip(sorted(us,key=lambda x:(x['frame'],x['id'])),sorted(ou,key=lambda x:(int(x['upload_adv']),int(x['id'])))):
        u['reported_queue_ms']=v['queue_ms']
        assert (u['id'],u['frame']+60,u['resident'],int(bool(u['main'])))==tuple(int(v[x]) for x in ('id','upload_adv','resident','needed_while_resident'))
        assert u['evict']==(int(v['evict_adv'])-60 if v['evict_adv'] else None)
    assert len(us)==len(ou)==orig['traffic']['uploads']
    uploads.extend(us)
    for q in failures:
        if q['uploaded']!=None:
            q['used']=int(next(u['main'] for u in us if u['id']==q['id'] and u['frame']==q['uploaded'])>0)
    retries.extend(failures)
    for label,vals in [('lead+flight',fut),('flight',[a for a in fut if a['frame']>=0]),('flight>zero',[a for a in fut if a['frame']>=0 and a['past_zero']])]:
        future_need=[a for a in vals if a['first_need']!=None]
        ahead_summary.append(dict(run=name,window=label,entries=len(vals),request=sum(a['request'] for a in vals),skip=sum(a['skip'] for a in vals),upload=sum(a['upload'] for a in vals),need_later=len(future_need),need_in_plan=sum(a['first_need']<a['end'] for a in future_need),lag=stats([a['first_need']-a['frame'] for a in future_need])))
    for label,vals in [('evicted',[u for u in us if not u['main'] and u['evict']!=None]),('end',[u for u in us if not u['main'] and u['evict']==None])]:
        tree=[u for u in vals if u['fol_tree']]
        shadow.append(dict(run=name,window=label,count=len(vals),charged=sum(u['charged'] for u in vals),resident=sum(u['resident'] for u in vals),tree=len(tree),tree_resident=sum(u['resident'] for u in tree),tree_ids=[u['id'] for u in tree]))
    queued=[float(v['queue_ms']) for v in ou if v['queue_ms']]
    redeployed=[q for q in failures if q['uploaded']!=None]
    checks.append(dict(run=name,uploads=len(us),negative=sum(x<0 for x in queued),absent=len(us)-len(queued),min_ms=min(queued),done_before_request=units['reverse'],budget_skip=len(failures),retry_upload=len(redeployed),retry_used=sum(q['used'] for q in redeployed),retry_gen_ms=round(sum(q['gen_us'] for q in redeployed)/1e3,3),retry_cost=sum(q['charged'] for q in redeployed),pending_end=len(job)))
    assert len(job)==1
    assert all(r['city_drawn']==fr[i]['city_drawn'] and r['city_vis']==fr[i]['city_vis'] for i,r in enumerate(rr))
    es=[e for e in eps if e['run']==name]
    assert len(es)==len(oe)
    for e in es:
        a=next(x for x in oe if int(x['id'])==e['id'] and int(x['start'])==e['start'])
        assert int(a['end'])==e['end'] and int(a['late'])==(e['initial']!='hit')
        assert e['ready']==(e['start']+int(a['wait_frames']) if a['wait_frames'] else None)
        e.update(reported=a['cause'],predicted=int(a['predicted']),lead=a['lead_frames'])
    fs=[r for r in rows if r['frame']>=0]
    flights=[r for r in es if r['start']>=0]
    serving=[r for r in misslog if r['run']==name and r['frame']>=0 and r['request']!='']
    summary.append(dict(run=name,ep=len(flights),initial=dict(Counter(r['initial'] for r in flights)),later_ready=sum(r['ready']!=None for r in flights),earlier_ahead=sum(r['previous_extra'] for r in flights),reported_prediction=sum(r['predicted'] for r in flights),pending_budget_only=sum(r['pending'] and r['miss']==r['budget'] for r in fs),last_block_or_skip=max(r['frame'] for r in rows if r['blocked']+r['skip']),request_age=dict(Counter(r['frame']-r['request'] for r in serving)),main_same_as_ref=sum(r['miss_ids']==fr[i]['miss_ids'] for i,r in enumerate(rr) if i>=60),active_same_as_ref=sum(r['active_hash']==fr[i]['active_hash'] for i,r in enumerate(rr) if i>=60)))
    for win,start,end in windows:
        subrows=rows[start+60:end+60]
        def total(k):return sum(r[k] for r in subrows)
        if win in ('flight','lead'):
            a=orig['groups']['measured' if win=='flight' else 'preroll']['frames']
            assert (total('miss'),total('need'),total('pending'),total('budget'))==tuple(a[x] for x in ('miss_tile_frames','need_tile_frames','pending_frames','miss_unplanned'))
        roll.append(dict(run=name,window=win,n=len(subrows),**{k:total(k) for k in 'rank_order_diff rank_set_diff no_drift_diff no_drift_need_diff pending need miss budget inflight work done blocked skip offplan_jobs fol city district p0_under district_under extra drift boosted'.split()},miss_frames=sum(r['miss']>0 for r in subrows),if_frames=sum(r['inflight']>0 for r in subrows),district_frames=sum(r['district_under']>0 for r in subrows),min_dist=round(min(r['dmin'] for r in subrows if r['dmin']!=None),2),max_dist=round(max(r['dmax'] for r in subrows if r['dmax']!=None),2)))
    print(name,'ok',flush=True)
for file,data in [('checks',checks),('retries',retries),('ahead_summary',ahead_summary),('shadow',shadow),('summary',summary),('inputs',registry),('runs',runsum),('windows',roll),('frames',full),('miss',misslog),('episodes',eps),('uploads',uploads),('ahead',pred)]:
    put(file,data)
assert all(sha(D/'proof/AA'/lib)==expected for lib,expected in refmeta['libs'].items())
meta['shared']={k:refmeta[k] for k in ['exe','libs','route']}
(out/'audit.json').write_text(json.dumps(meta,indent=2))
