"""Cross-build comparisons. Only consume individually validated runs."""
from pathlib import Path
import os,runpy,csv,json,math,collections,statistics,hashlib,itertools,bisect,sys
D=Path(os.environ['D']);W=Path(os.environ['W']);dest=Path(os.environ['DEL'])/'data'
q=runpy.run_path(str(W/'platform/Apple/duo-results.py'))
median=statistics.median;pct=q['percentile']
ids=[f'{i:02d}' for i in range(1,57)]
vers=(188,159,192); modes=('native','balanced')
# Each time slot repeats the original 14 poses and the same continuous start of the route.
length=[9,8,6,5,8,5,7,5,5,5,5,5,5,12]
def group(rows,k='id'):
    out=collections.defaultdict(list)
    for r in rows:out[r[k]].append(r)
    return out
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def flight(p):
    return [{k:(v if k in ('id','scene') else float(v)) for k,v in row.items()} for row in read(p/'flight.csv')]
def save(name,L):
    if not L:return
    keys=list(dict.fromkeys(k for row in L for k in row))
    with (dest/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        w.writerows(({k:round(v,5) if type(v)==float else v for k,v in row.items()} for row in L))
def per(v,i):return ['白天','黄昏',('暮光' if v==192 else '落日'),'夜间'][i]
def fields(v,m,id=None):
    if id is None:return dict(build=v,mode=m)
    i=(int(id)-1)//14
    return dict(build=v,mode=m,id=id,slot=i+1,period=per(v,i),route=(int(id)-1)%14+1)
def expected(idx,t):
    # Aircraft position and speed are sampled at the nearest simulation tick, cameras in elapsed time.
    i=(int(idx)-1)%14
    def s(x):
        u=min(1.,max(0.,x));return u*u*(3-2*u),6*u*(1-u)
    def pose(t):
        if i<5:
            u=t+sum(length[:i])
            a,da=s((u-9)/6);b,db=s((u-17)/7);e,de=s((u-16)/13);d,dd=s((u-26)/10)
            x,y,z=1700+1000*e,15+165*a+435*b-275*d,3300-214*u
            vx,vy,vz=1000*de/13,165*da/6+435*db/7-275*dd/10,-214
            return x,y,z,math.hypot(vx,vy,vz),360*s((u-23)/5)[0],math.degrees(math.atan2(vx,-vz))-10*e,-10-9*b
        if i==13:
            a=min(10,max(0,t-1))
            return 1850,690,1390-(200*t+10*a*a+200*max(0,t-11)),200+20*a,0,4,-16
        x,y,z,vx,vz,yaw,pitch=[
        (2930,195,-340,0,-183,3,-19),(2670,263,-2530,0,-185,-19,-15),
        (2310,212,6730,0,-175,3,-27),(6620,2620,-5040,0,-246,-10,-22),
        (-8110,816,4410,165,0,84,-12),(460,1270,-5250,-205,0,-54,-23),
        (3300,910,-680,-168,0,-41,-24),(2910,580,-1170,0,-184,-8,-22)][i-5]
        return x+vx*t,y,z+vz*t,math.hypot(vx,vz),0,yaw,pitch
    return pose(round(t*120)/120)[:4]+pose(t)[4:]
def route_errors(rows):
    se=[];ang=[];dv=[]
    for r in rows:
        e=expected(r['id'],r['t'])
        se.append(math.dist(e[:3],[r[k] for k in ['x','y','z']]))
        dv.append(abs(e[3]-r['speed']))
        ang.append(max(abs(e[i+4]-r[k]) for i,k in enumerate(('bank','yaw','pitch'))))
    return dict(position_p99_m=pct(se,.99),position_max_m=max(se),angle_max_deg=max(ang),speed_max_mps=max(dv),p_gt_4m=sum(x>4 for x in se))
def reduce(rows):
    groups=group(rows)
    base=q['analyze'](rows)
    assert base['missing']==base['bad_gpu']==0
    gaps=[];gr=[];mins=[]
    for idx,rs in groups.items():
        ts=[r['present_s'] for r in rs]
        for i,t in enumerate(ts):
            if i:
                gaps.append(1000*(t-ts[i-1]))
                gr.append(1000*(rs[i]['gpu_end_s']-rs[i-1]['gpu_end_s']))
            if t+1<=ts[-1]:mins.append((bisect.bisect_right(ts,t+1)-i-1,idx,rs[i]['t']))
    assert min(gaps)>0 and min(mins)[0]==base['worst_1s']
    base['gpu_span_med_ms']=base.pop('gpu_med');base['gpu_span_p95_ms']=base.pop('gpu_p95')
    return dict(n_legs=len(groups),**base,worst_id=min(mins)[1],worst_start_s=min(mins)[2],
        gt50=sum(x>50 for x in gaps),gt100=sum(x>100 for x in gaps),
        gpu_gap_med_ms=median(gr),gpu_gap_p95_ms=pct(gr,.95),gpu_gap_max_ms=max(gr),
        encode_med_ms=median(r['encode_ms'] for r in rows),heat2_pct=100*sum(r['thermal']==2 for r in rows)/len(rows))
def banks():
    yield 'all',ids
    yield 'same-sun',ids[:28]+ids[42:]
    for i in range(4):yield str(i+1),ids[14*i:14*i+14]
    yield 'city',[i for i in ids if (int(i)-1)%14 in [1,2,3,4,5,6,11,12]]
    for l in range(14):yield f'route-{l+1:02d}',ids[l::14]
def passkey(name):
    return {'Survey and flight':'main','coast':'main','Planar reflection':'mirror','planar reflection':'mirror','Articulated aircraft sunlight':'sun','sun depth':'sun','Cloud volume':'cloud','wind and extinction':'cloud','Edge AA and grade':'aa','final AA':'aa','Composite':'composite','Condensation':'vapour','condensation':'vapour'}.get(name,'other')
def valid(v,m,mode):
    folders=D/'raw'/str(v)/m
    for label in choices.get(f'{v}-{m}-{mode}', ['hot','run1'] if mode=='stages' else ['run1']):
        r=folders/label/mode
        if not (r/'valid.json').exists():continue
        vj=json.loads((r/'valid.json').read_text())
        assert vj['source_build']==v and vj['ids']==ids and vj['mode']==mode and vj['quality']==(2 if m=='native' else 1)
        f=r/'data/flight.csv'
        assert hashlib.sha256(f.read_bytes()).hexdigest()==vj['sha256']
        rs=flight(r/'data');assert len(rs)==vj['samples'] and list(group(rs))==ids
        assert all(x['status']==4 and x['rt']==1 and x['fx']==(m=='balanced') and x['low_power']==0 and x['interrupted']==0 and x['period']==(int(x['id'])-1)//14 for x in rs)
        inputs.append(dict(**fields(v,m),capture=mode,run=label,install=vj['build'],start=vj['started'],end=vj['done'],frames=len(rs),input_x=vj['resolution'][0],input_y=vj['resolution'][1],output_x=vj['resolution'][2],output_y=vj['resolution'][3],min_heat=int(min(x['thermal'] for x in rs)),max_heat=int(max(x['thermal'] for x in rs)),pending=sum(int(x['streaming']) for x in rs),missing_warmup=sum(x['present_s']<=0 and x['t']<0 for x in rs) if mode=='timing' else '',hash=vj['sha256'],raw=str(f)))
        return r/'data',rs
    return None,None
def analyze(v,m):
    pp,prs=valid(v,m,'photos')
    if prs:
        for r in prs:
            assert len(prs)==56
            old=anchor[r['id']]
            pose=('scene','t','x','y','z','bank','yaw','pitch','speed','mach')
            diff=[k for k in pose if r[k]!=old[k]]
            poses.append(dict(**fields(v,m,r['id']),**{k:r[k] for k in pose},pending=int(r['streaming']),diff=' '.join(diff)))
    tp,trs=valid(v,m,'timing')
    if trs:
        raw=group(trs); timed=[r for r in trs if r['t']>=0]
        assert all(a['present_s']<b['present_s'] for a,b in zip(timed,timed[1:]))
        gr=group(timed)
        for idx,rs in gr.items():
            row=fields(v,m,idx)
            dct=reduce(rs)
            legs.append(dict(**row,scene=rs[0]['scene'],**dct))
            qc.append(dict(**row,scene=rs[0]['scene'],first=rs[0]['t'],last=rs[-1]['t'],duration=length[row['route']-1],max_sample_gap_s=max(b['t']-a['t'] for a,b in zip(rs,rs[1:])),**route_errors(rs)))
            if row['route']==14:
                for sec in range(12):
                    pairs=[(r,(r['present_s']-a['present_s'])*1000) for a,r in zip(raw[idx],raw[idx][1:]) if sec<=r['t']<sec+1 and a['present_s']>0]
                    if pairs:
                        bins.append(dict(**row,second=sec,frames=len(pairs),mach=median(p[0]['mach'] for p in pairs),mean_gap_ms=statistics.mean(p[1] for p in pairs),max_gap_ms=max(p[1] for p in pairs)))
        for tag,ns in banks():
            batch=[r for i in ns for r in gr[i]]
            assert len(group(batch))==len(ns)
            summaries.append(dict(**fields(v,m),subset=tag,period=per(v,int(tag)-1) if tag.isdigit() else '',**reduce(batch)))
        for i in [14,28,42]:
            x,y=raw[ids[i-1]][-1],raw[ids[i]][0]
            transition.append(dict(**fields(v,m),to=ids[i],from_id=ids[i-1],gpu_gap_ms=(y['gpu_end_s']-x['gpu_end_s'])*1000,present_gap_ms=(y['present_s']-x['present_s'])*1000 if min(x['present_s'],y['present_s'])>0 else '',heat=y['thermal']))
    sp,srs=valid(v,m,'stages')
    if srs:
        mps=group(srs); ss=read(sp/'summary.csv')
        for s in ss:
            i=s['id']; rs=mps[i][1:];assert len(rs)==8
            passes.append(dict(**fields(v,m,i),scene=rs[0]['scene'],key=passkey(s['stage']),**{k:(float(x) if k not in ('stage','id','samples') else int(x) if k=='samples' else x) for k,x in s.items() if k!='id'},thermal_min=int(min(r['thermal'] for r in rs)),thermal_max=int(max(r['thermal'] for r in rs))))
        for tag,ns in banks():
            for key,records in group([r for r in passes if r['build']==v and r['mode']==m and r['id'] in ns],'stage').items():
                stages.append(dict(**fields(v,m),subset=tag,key=passkey(key),stage=key,count=len(records),thermal_min=min(r['thermal_min'] for r in records),thermal_max=max(r['thermal_max'] for r in records),vertex_med_ms=median(r['vertex_ms'] for r in records),fragment_med_ms=median(r['fragment_ms'] for r in records),vertex_mean_ms=statistics.mean(r['vertex_ms'] for r in records),fragment_mean_ms=statistics.mean(r['fragment_ms'] for r in records)))
choices=json.loads((D/'ops/selected.json').read_text()) if (D/'ops/selected.json').exists() else {}
inputs=[];legs=[];qc=[];poses=[];passes=[];summaries=[];stages=[];transition=[];bins=[]
anchor={r['id']:r for r in flight(D/'raw/192/native/run1/photos/data')}
for v,m in itertools.product(vers,modes):analyze(v,m)
for k,x in dict(runs=inputs,legs=legs,tracks=qc,poses=poses,passes=passes,performance=summaries,stages=stages,switches=transition,mach=bins).items():save(k,x)
for s in summaries:
    if s['subset'] in ['all','1','2','3','4']: print(*(s[k] for k in ('build','mode','subset','fps','worst_1s','worst_id','p95','gt100','thermal_min','thermal_max')))
print(len(inputs),'runs',len(poses),'shots',sum(bool(r['diff']) for r in poses),'pose mismatches',len(legs),'legs',len(passes),'counter groups')
if qc:print('max pose error',*(max(r[k] for r in qc) for k in ('position_max_m','angle_max_deg','speed_max_mps')))
if '--final' in sys.argv:
    assert len(inputs)==18 and len(poses)==len(qc)==len(legs)==336 and not any(r['diff'] for r in poses)
