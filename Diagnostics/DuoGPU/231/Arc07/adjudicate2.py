"""Positions and clocks are from frozen 231. Strict defect screen is additive only."""
import analysis231 as a
from collect import *
import copy

def detail(t):
    m=t['meta']
    c=ABLATE.index(m['mode'])
    k={2:'FK',4:'FTW',5:'FRQ',7:'FK'}.get(c)
    require(c==m['selector'] and m['selected_sha']==(certified(231)['diag'][k] if k else ''),'linked shader hash')
    f=rows(P/'runs'/t['meta']['name']/'data/flight.csv')
    clocks=[(a.sw.ticks(r['t']),int(r['streaming'])) for r in f]
    for k,(lo,hi) in a.WINDOWS.items():
        start=lo*a.HZ//100
        events=[((round(T*a.HZ)-start)//a.BIN,n,b) for T,n,b in t['events'][k]]
        st=[]; trace=[]
        for left,right,n,_ in t['bins'][k]:
            v=[flag for tick,flag in clocks if round(left*a.HZ)<=tick<round(right*a.HZ)]
            require(n==len(v),'pair alignment')
            st.append('?' if not n else '0' if not any(v) else '1' if all(v) else 'm')
            trace.append(sum(v))
        t.setdefault('tracking',{})[k]=dict(upload=events,state=''.join(st),pending=trace)
    return t

def comp(x,y,k):
    c=a.compare(x,y,k);left=x['windows'][k];right=y['windows'][k]
    old=c.pop('valid'); why=[c['reason']] if c['reason'] else []
    rank=k=='town' and x['meta']['mode']=='f' and y['meta']['mode'] in ABLATE[2:7]
    reason='primary' if rank else 'drift' if k=='town' and y['meta']['mode']=='f' else 'interaction' if k=='town' else 'corroborating' if k=='zero' else 'tail_reference' if k in ('low','away') else 'secondary'
    if any(left[key]!=right[key] for key in ['prior_uploads','prior_bytes']):why.append('incoming')
    if c['matched']!=c['bins']:why.append('missing-bin')
    lx,ry=x['tracking'][k],y['tracking'][k]
    if lx['upload']!=ry['upload']:why.append('upload-group/bin')
    for row in [x,y]:
        w=row['windows'][k]
        if row['meta']['mode'] in ('half-blocks','color-half') and not (0<w['face_tris']<w['full_face_tris'] and w['tris']<w['full_tris']):why.append('no-reduction')
    if y['meta']['mode']=='no-planar' and (right['planar_skipped']!=right['frames'] or right['planar'] or left['planar']!=left['frames'] or left['planar_skipped']):why.append('planar-mixed')
    warn=[]
    if left['entry_overlap']!=right['entry_overlap']:warn.append('gpu-entry-overlap')
    if left['pending'] or right['pending']:
        if lx['state']!=ry['state']:warn.append('pending-bin')
        elif lx['pending']!=ry['pending']:warn.append('pending-count')
    c.update(warning=' / '.join(warn),role=reason,left_tail=x['bins'][k][-1][2],right_tail=y['bins'][k][-1][2],
        stream_l=lx['state'],stream_r=ry['state'],pending_l=left['pending'],pending_r=right['pending'],
        base_screen=old,match=not why,rank_eligible=rank and not why,residency_proven=False,causal=False,reason=' / '.join(why))
    return c

def drift(results,fs):
    """Never grant a release decision. A reversal disqualifies the affected rankings."""
    q=[z for z in results if z['role']=='primary']
    modes=sorted({z['right'] for z in q}); names=[t['meta']['name'] for t in fs]
    out={};series={};both={};sizes={};status={};detail={}
    for y in modes:
        series[y]=s=[next((r['paired_delta'] for r in q if r['left']==n and r['right']==y and r['rank_eligible']),None) for n in names]
        v=[(n,x)for n,x in zip(names,s) if x is not None]
        if not v: status[y]='unmatched';continue
        if len(v)==1:
            x=v[0][1]
            status[y]='unconfirmed-repeat-needed' if 1<=x<=2.5 else 'low-confidence' if x>2.5 else 'single-under-threshold'
            continue
        # Bookend the intervention, never select the two most favourable references.
        u,l=v[0];w,h=v[-1]
        d=next((r for r in results if r['role']=='drift' and r['left']==u and r['right']==w and r['match']),None)
        if not d or not u<y<w:status[y]='no-controlled-bracket';continue
        res=[x for _,x in v]
        delta=d['paired_delta'];sizes[y]=abs(delta)
        detail[y]=dict(first=u,last=w,drift=delta)
        if min(res)<1<=max(res):status[y]='threshold-cross'
        elif max(res)<1:status[y]='below-threshold'
        elif abs(delta)>=min(res):status[y]='drift-sized'
        else:both[y]=dict(v);status[y]='direction-only'
    for y,p in both.items():
        for z,r in both.items():
            if y==z:continue
            if set(p)!=set(r):status[y]='different-references';continue
            ds=[p[n]-r[n] for n in p]
            if min(ds)<=0<=max(ds):status[y]='order-unstable'
            elif min(map(abs,ds))<=max(sizes[y],sizes[z]):status[y]='smaller-than-drift'
    return dict(refs=names,eligible_only=series,controlled=detail,eligible_status=status,
        ranked=[z for z in sorted(both,key=lambda k:min(both[k].values()),reverse=True) if status[z]=='direction-only'],can_claim_gain=False)
def ledger():
    names=[];takes=[];ex={};trail=[];last=None
    for i,p in enumerate(sorted((P/'device').glob('start-*.json')),1):
        ticket=load(p); name=slug(ticket['name']); d=P/'runs'/name
        require(1<=i<=20 and name.startswith(f'{i:02d}-') and p.name==f'start-{i:02d}.json' and sha(d/'spec.json')==ticket['spec'],'ticket')
        spec=load(d/'spec.json'); start=datetime.datetime.fromisoformat(ticket['at']).timestamp()
        end=load(d/'ended.json'); cool=None if last is None else start-last
        require((cool is None or cool>=179.999) and end['epoch']>=start and abs(end['epoch']-datetime.datetime.fromisoformat(end['at']).timestamp())<.100,'time')
        names.append(name); last=end['epoch']
        if (d/'record.json').exists():
            require(spec.get('purpose') is None and not (d/'exception.json').exists(),'score contamination')
            takes.append(detail(a.take(name)));result='screen'
        elif (d/'exception.json').exists():result=ex[name]=load(d/'exception.json')['reason']
        elif (d/'trace-only.json').exists() and spec['purpose']=='trace-only':result=ex[name]='trace-only'
        elif (d/'running.json').exists() and spec['kind']=='ordinary' and spec['args']==[]:result=ex[name]='ordinary'
        else:raise ValueError('unclosed '+name)
        if name.endswith(('-trace','-ordinary')):require(load(P/'device'/(name+'-seal.json'))['files']==tree(d),'seal')
        trail.append(dict(name=name,start=ticket['at'],end=end['at'],cooldown_s=cool,mode=spec['ablate'],args=' '.join(spec['args']),status=result,remaining=20-i))
    require(names==sorted(d.name for d in (P/'runs').iterdir() if d.is_dir()),'orphan')
    return takes,ex,trail

def self_test(takes):
    x=takes[0]; k='town'; d=copy.deepcopy(x)
    assert comp(x,d,k)['match']
    for edit in ['incoming','empty','half','group','thermal','state','skip']:
        r=copy.deepcopy(x);w=r['windows'][k]
        if edit=='incoming':w['prior_uploads']+=1
        if edit=='empty':r['bins'][k]=[[u,v,0,None]for u,v,_,_ in r['bins'][k]]
        if edit=='half':r['meta']['mode']='half-blocks'
        if edit=='group':r['tracking'][k]['upload']=[(0,3,2665020)]
        if edit=='thermal':r['meta']['thermal']=9
        if edit=='state':r['tracking'][k]['state']='?';assert comp(x,r,k)['match'] and 'pending-bin' in comp(x,r,k)['warning'];continue
        if edit=='skip':w['boundary_skips']+=1
        assert not comp(x,r,k)['match'],edit
    assert not comp(x,d,'low')['rank_eligible']
    print('9 gate controls OK')

def save_safe(out,takes,excluded):
    out.mkdir(parents=True)
    put(out/'summary.json',dict(takes=takes,excluded=excluded))
    output(out/'trials.csv',[t['meta'] for t in takes])
    output(out/'excluded.csv',[dict(name=n,reason=r)for n,r in excluded.items()] or [dict(name='',reason='none')])
    output(out/'cuts.csv',[dict(name=t['meta']['name'],**c)for t in takes for c in t['cuts']])
    for k in ('early','windows'):
        output(out/(k+'.csv'),[dict(name=t['meta']['name'],window=s,**c) for t in takes for s,c in t[k].items()])
    output(out/'bins.csv',[dict(name=t['meta']['name'],window=k,lo=a,hi=b,n=n,ms=v)for t in takes for k,seq in t['bins'].items() for a,b,n,v in seq])
    output(out/'events.csv',[dict(name=t['meta']['name'],window=k,t=a,count=b,charged=c)for t in takes for k,seq in t['events'].items()for a,b,c in seq])
    pairs=[a.compare(x,y,k) for x in takes for y in takes if (x['meta']['mode']=='f' and x is not y and (y['meta']['mode']!='f' or x['meta']['name']<y['meta']['name']) or x['meta']['mode']=='facade-color' and y['meta']['mode']=='color-half') for k in a.WINDOWS]
    if pairs:output(out/'compare.csv',pairs)
    put(out/'proof.json',dict(date=now(),analyzer=sha(Path(__file__)),consumption=tree(out)))
def main():
    a.sw.check()
    ts,ex,trail=ledger();self_test(ts)
    out=P/'analysis'/slug(sys.argv[1]);save_safe(out,ts,ex)
    fs=[x for x in ts if x['meta']['mode']=='f']
    rr=[comp(x,y,k)for x in ts for y in ts for k in a.WINDOWS if (x in fs and (y not in fs and y['meta']['mode']!='color-half' or x['meta']['name']<y['meta']['name'] and y in fs)) or (x['meta']['mode'],y['meta']['mode'])==('facade-color','color-half')]
    output(out/'ledger.csv',trail);output(out/'screen.csv',rr);p=drift(rr,fs);put(out/'drift.json',p)
    put(out/'final-proof.json',dict(at=now(),frozen=sha(P/'analysis231.py'),audit=sha(Path(__file__)),files=tree(out)))
    print(p)
if __name__=='__main__':main()
