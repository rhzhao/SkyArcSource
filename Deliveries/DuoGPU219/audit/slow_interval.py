"""Independent event-time reconstruction. Usage: python3 -IB slow_interval.py timing new_output
Frame residence intervals on the GPU timeline may overlap. Busy means at least one
recorded command's timestamp range covers the instant, not measured utilization.
"""
import csv,json,hashlib,argparse,statistics,collections,bisect
from pathlib import Path
from decimal import Decimal
HZ=100_000_000
MS=100_000
def need(ok,label):
    if not ok:raise ValueError(label)
def csvin(file):
    with file.open(encoding='utf8',newline='')as stream:
        return list(csv.DictReader(stream))
def save(file,rows):
    with file.open('x',encoding='utf8',newline='')as stream:
        wr=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()
def clock(s):
    z=Decimal(s)*HZ
    need(z.is_finite() and z==int(z),'time quantization')
    return int(z)
def spans(displays):
    need(displays and all(j>i for i,j in zip(displays,displays[1:])),'display order')
    for i,t in enumerate(displays):
        if t+HZ>displays[-1]:break
        j=bisect.bisect_right(displays,t+HZ)
        yield j-i-1,i,j
def cover(times,start,stop):
    need(stop>start,'empty window')
    changes=collections.Counter({start:0,stop:0})
    length=0
    for s,e in times:
        need(s<e,'invalid fence')
        a=max(s,start); b=min(e,stop)
        if b>a:
            changes[a]+=1;changes[b]-=1;length+=b-a
    rc=collections.Counter()
    count=0;last=start
    for t,delta in sorted(changes.items()):
        if t>last:rc[count]+=t-last
        count+=delta;last=t
        need(count>=0,'unmatched exit')
    need(count==0 and sum(rc.values())==stop-start and sum(k*v for k,v in rc.items())==length,'interval mismatch')
    return rc
def check():
    need(list(spans([1,HZ,1+HZ,2*HZ,2*HZ+1]))==[(2,0,3),(2,1,4),(2,2,5)],'equals end')
    need(list(spans([7,8+HZ]))==[(0,0,1)],'slow frames')
    need(cover([(-4,2),(0,3),(1,2),(3,4),(6,9),(10,12)],0,8)=={0:2,1:4,2:1,3:1},'clipped intersections')
    need(cover([(0,3),(3,5)],0,5)=={1:5},'touch')
    need(cover([],3,7)=={0:4},'idle')
    for func,a in [(cover,([(1,0)],1,2)),(cover,([],4,4)),(lambda z:list(spans(z)),([1,1,2],)),(clock,('1.000000001',))]:
        try:func(*a)
        except ValueError:continue
        raise RuntimeError('accepted malformed input')
def median(xs):
    return statistics.median(xs)
def zone(t):
    for a,b,label in [(0,50,'opening'),(50,100,'later-opening'),(100,618,'approach'),(618,737,'port'),(737,860,'old-town'),(860,960,'dome'),(1430,1530,'lake'),(1630,1730,'east'),(1780,1880,'roof')]:
        if a*HZ//100<=t<b*HZ//100:return label
    return 'other'
def analyze(root,r,idx,slow):
    run=r['run']
    need('frames/'+run==idx['files']==r['frames_path'] and '/' not in run,'path')
    where=root/r['frames_path']
    need(where.resolve().parent==(root/'frames').resolve(),'path escape')
    for fn in ('flight.csv','nora.csv'):
        need(sha(where/fn)==idx[fn],'frame digest')
    n=csvin(where/'nora.csv');f=csvin(where/'flight.csv')
    need(len(f)==len(n)==int(r['frames']),'rows')
    all_times=[];form=[];work=[]
    for i,(x,y) in enumerate(zip(f,n),1):
        t=clock(x['t']);u=clock(y['submit_s']);g=clock(x['gpu_start_s']);e=clock(x['gpu_end_s']);p=clock(x['present_s'])
        need(i==int(y['serial']) and x['t']==y['t'] and x['id']==y['id'] and 0<u<=g<e,'clock or join')
        all_times.append((g,e))
        if int(y['uploads']):work.append((g,e))
        if t<0:continue
        need(p>=e and y['present_seen']=='1' and (not form or t>=form[-1]['t']),'formal')
        form.append(dict(t=t,u=u,g=g,e=e,p=p,ser=i,up=int(y['uploads']),b=int(y['charged_bytes']),planar=int(y['planar']),busy=int(y['in_flight']),draw=float(x['drawable_ms']),enc=float(x['encode_ms']),cpu=float(x['cpu_ms'])))
    show=[a['p']for a in form];route=[a['t']for a in form]
    options=list(spans(show))
    low=min(v[0] for v in options)
    worst=[v for v in options if v[0]==low]
    need(low==int(r['all_worst']) and len(form)==int(r['all_frames']),'baseline')
    _,i,j=worst[0];begin=show[i];end=begin+HZ
    need(begin==int(r['all_start_tick']) and clock(r['all_start'])==route[i],'open')
    items=form[i+1:j]
    need([(int(x['serial']),int(x['show']))for x in slow]==[(a['ser'],a['p'])for a in items],'slow membership')
    head={k:r[k]for k in ('run','block','build','p','q','stage','slot','arm','valid_flight','usable_block')}
    ties=[]
    for _,a,b in worst:
        ties.append(dict(**head,first=int(a==i),minimum=low,open_serial=form[a]['ser'],close_serial=form[b-1]['ser'],open_tick=show[a],window_end_tick=show[a]+HZ,
                         start_s=route[a]/HZ,last_s=route[b-1]/HZ,place=zone(route[a]),first_half=int(route[a]<HZ//2),
                         dome_visible=sum(860000000<=t<960000000 for t in route[a+1:b]),charge=sum(x['b'] for x in form[a+1:b])))
    extra={}
    for name,t in [('after_500',HZ//2),('after_1000',HZ),('after_2000',2*HZ)]:
        v=min(c for c,a,b in options if route[a]>=t)
        extra[name]=v
    need(extra['after_500']==int(r['steady_worst']),'offset check')
    for name,s,e in [('oldtown',737,960),('east',1630,1730)]:
        # right endpoint may lie exactly on the last included image timestamp
        selected=[c for c,a,b in options if route[a]>=s*HZ//100 and show[a]+HZ<=show[bisect.bisect_left(route,e*HZ//100)-1]]
        extra[name+'_one_second']=min(selected,default='')
    need(extra['oldtown_one_second']==int(r['oldtown_worst']),'oldtown')
    busy=cover(all_times,begin,end); uploaded=cover(work,begin,end)
    display=[]
    for k in range(i+1,min(j+1,len(form))):
        a=form[k-1];b=form[k];p0=a['p'];p1=min(b['p'],end)
        if p0>=p1:continue
        diff=b['p']-p0;step=b['e']-a['e'];delay=(b['p']-b['e'])-(p0-a['e'])
        need(diff==step+delay and step==(b['g']-a['e'])+(b['e']-b['g']),'endpoint identity')
        display.append(dict(**head,from_serial=a['ser'],to_serial=b['ser'],start_s=a['t']/HZ,stop_s=b['t']/HZ,elapsed_ms=diff/MS,
            in_window_ms=(p1-p0)/MS,partial=int(p1<b['p']),gpu_end_step_ms=step/MS,post_gpu_delay_change_ms=delay/MS,
            start_minus_prev_end_ms=(b['g']-a['e'])/MS,gpu_ms=(b['e']-b['g'])/MS,submit_to_start_ms=(b['g']-b['u'])/MS,
            present_delay_ms=(b['p']-b['e'])/MS,in_flight=b['busy'],uploads=b['up'],charged_bytes=b['b'],drawable_ms=b['draw'],encode_ms=b['enc']))
    need(round(sum(x['in_window_ms'] for x in display)*MS)==HZ,'edge closure')
    complete=[x for x in display if not x['partial']]
    need(len(complete)==low,'full endpoints')
    row=dict(**head,minimum=low,eligible_starts=len(options),ties=len(ties),opens_before_half=ties[0]['first_half'],
             any_before_half=int(any(t['first_half'] for t in ties)),only_before_half=int(all(t['first_half'] for t in ties)),
             any_dome=int(any(t['dome_visible'] for t in ties)),any_dome_start=int(any(t['place']=='dome' for t in ties)),
             all_endpoints_upload=int(all(x['up']>0 for x in items)),upload_endpoints=sum(x['up']>0 for x in items),
             upload_count=sum(x['up']for x in items),charged_bytes=sum(x['b']for x in items),inflight3=sum(x['busy']==3 for x in items),
             no_command_ms=busy[0]/MS,single_ms=busy[1]/MS,multiple_ms=(HZ-busy[1]-busy[0])/MS,
             charge_command_ms=(HZ-uploaded[0])/MS,max_concurrent=max(busy),mean_gpu_span_ms=round(statistics.mean((x['e']-x['g'])/MS for x in items),5),
             drawable_median_ms=median(x['draw']for x in items),cpu_median_ms=median(x['cpu']for x in items),encode_median_ms=median(x['enc']for x in items),
             intervals_with_overlap=sum(x['start_minus_prev_end_ms']<0 for x in complete),
             endpoint_duration_ms=(show[j-1]-show[i])/MS,command_end_span_ms=(items[-1]['e']-form[i]['e'])/MS,
             delay_delta_ms=((items[-1]['p']-items[-1]['e'])-(form[i]['p']-form[i]['e']))/MS,
             right_edge_ms=(end-show[j-1])/MS,**extra)
    return row,ties,display
def aggregate(label,rs):
    out=dict(scope=label,runs=len(rs),eligible=sum(x['eligible_starts'] for x in rs),ties=sum(x['ties'] for x in rs),tied_runs=sum(x['ties']>1 for x in rs))
    for s in ['opens_before_half','any_before_half','only_before_half','any_dome','any_dome_start','minimum','all_endpoints_upload','upload_endpoints','inflight3','intervals_with_overlap']:
        out[s]=sum(x[s]for x in rs)
    out['no_gaps']=sum(x['no_command_ms']==0 for x in rs)
    out['east_full_second']=sum(x['east_one_second']!=''for x in rs)
    for s in ['minimum','after_500','after_1000','after_2000','oldtown_one_second','no_command_ms','multiple_ms','charge_command_ms','charged_bytes','drawable_median_ms','encode_median_ms','cpu_median_ms','right_edge_ms']:
        out[s+'_median']=median(x[s] for x in rs)
    for s in ['minimum','after_500','after_1000','after_2000','oldtown_one_second']:
        out[s+'_30']=sum(x[s]>=30 for x in rs)
    return out
def main(root,out):
    check()
    index={r['run']:r for r in csvin(root/'frame-index.csv')}
    hits=collections.defaultdict(list)
    for x in csvin(root/'slowest-second.csv'):hits[x['run']].append(x)
    runs=csvin(root/'runs.csv')
    need(len(runs)==len(index)==len(hits) and set(index)==set(hits)==set(r['run']for r in runs),'sample count')
    summaries=[]; ties=[]; steps=[]
    for r in runs:
        s,t,d=analyze(root,r,index[r['run']],hits[r['run']]);summaries.append(s);ties+=t;steps+=d
    used=[s for s in summaries if s['usable_block']=='True']
    tabs=[aggregate('all',summaries),aggregate('eligible',used)]
    for q in ('1','2'):
        for p in ('0','1'):
            tabs.append(aggregate('eligible-q'+q+'-p'+p,[s for s in used if s['q']==q and s['p']==p]))
    for block in dict.fromkeys(r['block'] for r in runs):
        tabs.append(aggregate(block,[s for s in summaries if s['block']==block]))
    out.mkdir(exist_ok=False,parents=True)
    outputs={'exposures':summaries,'equal-minima':ties,'intervals':steps,'groups':tabs}
    for code,values in outputs.items():save(out/(code+'.csv'),values)
    totals=dict(program=sha(Path(__file__)),counts={k:len(v)for k,v in outputs.items()},inputs={s:sha(root/s)for s in ('runs.csv','frame-index.csv','slowest-second.csv')},
                files={p.name:sha(p)for p in sorted(out.glob('*.csv'))},controls=9)
    (out/'summary.json').write_text(json.dumps(totals,indent=2)+'\n',encoding='utf8')
    print(totals['counts'])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('timing',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    main(args.timing,args.output)
