"""Positions and clocks are from frozen 231. Strict defect screen is additive only."""
import analysis231 as a
from collect import *
import copy

def detail(t):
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
    if any(left[key]!=right[key] for key in ['prior_uploads','prior_bytes','entry_overlap']):why.append('incoming')
    if c['matched']!=c['bins']:why.append('missing-bin')
    lx,ry=x['tracking'][k],y['tracking'][k]
    if lx['upload']!=ry['upload']:why.append('upload-group/bin')
    for row in [x,y]:
        w=row['windows'][k]
        if row['meta']['mode'] in ('half-blocks','color-half') and not (0<w['face_tris']<w['full_face_tris'] and w['tris']<w['full_tris']):why.append('no-reduction')
    if left['pending'] or right['pending']:
        if lx['state']!=ry['state']:why.append('pending-bin')
        elif lx['pending']!=ry['pending']:why.append('pending-count')
    c.update(role=reason,left_tail=x['bins'][k][-1][2],right_tail=y['bins'][k][-1][2],
        stream_l=lx['state'],stream_r=ry['state'],pending_l=left['pending'],pending_r=right['pending'],
        base_screen=old,match=not why,rank_eligible=rank and not why,residency_proven=False,causal=False,reason=' / '.join(why))
    return c

def drift(results,fs):
    """Never grant a release decision. A reversal disqualifies the affected rankings."""
    q=[z for z in results if z['role']=='primary']
    modes=sorted({z['right'] for z in q}); names=[t['meta']['name'] for t in fs]
    d=next((z for z in results if z['role']=='drift' and z['left']==names[0] and z['right']==names[-1]),None)
    both={};series={};status={}
    for y in modes:
        series[y]=s=[next((z['paired_delta'] for z in q if z['left']==n and z['right']==y and z['rank_eligible']),None)for n in names]
        status[y]='unmatched'
        if len(s)==2 and all(z is not None for z in s) and d and d['match'] and names[0]<y<names[-1]:
            both[y]=s
            if min(s)<1<=max(s):status[y]='threshold-cross'
            elif abs(d['paired_delta'])>=min(abs(z) for z in s):status[y]='drift-sized'
            elif max(s)<1:status[y]='below-threshold'
            else:status[y]='direction-only'
        elif len(s)==1 and s[0] is not None:
            status[y]='needs-end-F' if 1<=s[0]<=2.5 else 'low-confidence' if s[0]>2.5 else 'single-under-threshold'
    for y,(p,q) in both.items():
        for z,(u,v) in both.items():
            if y!=z and (p-u)*(q-v)<=0:status[y]='order-unstable'
    return dict(refs=names,eligible_only=series,paired_ref_delta=d['paired_delta'] if d and d['match'] else None,
        eligible_status=status,ranked=[z for z in sorted(both,key=lambda k:min(both[k]),reverse=True) if status[z]=='direction-only'],
        can_claim_gain=False)

def ledger():
    names=[];takes=[];ex={};trail=[];last=None
    for i,p in enumerate(sorted((P/'device').glob('start-*.json')),1):
        ticket=load(p); name=slug(ticket['name']); d=P/'runs'/name
        require(1<=i<=20 and name.startswith(f'{i:02d}-') and p.name==f'start-{i:02d}.json' and sha(d/'spec.json')==ticket['spec'],'ticket')
        spec=load(d/'spec.json'); start=datetime.datetime.fromisoformat(ticket['at']).timestamp()
        end=load(d/'ended.json'); cool=None if last is None else start-last
        require((cool is None or cool>=179.999) and end['epoch']>=start and abs(end['epoch']-datetime.datetime.fromisoformat(end['at']).timestamp())<.002,'time')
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
        if edit=='state':r['tracking'][k]['state']='?'
        if edit=='skip':w['boundary_skips']+=1
        assert not comp(x,r,k)['match'],edit
    assert not comp(x,d,'low')['rank_eligible']
    print('9 gate controls OK')

def main():
    a.sw.check()
    ts,ex,trail=ledger();self_test(ts)
    out=P/'analysis'/slug(sys.argv[1]);a.save(out,ts,ex)
    fs=[x for x in ts if x['meta']['mode']=='f']
    rr=[comp(x,y,k)for x in ts for y in ts for k in a.WINDOWS if (x in fs and (y not in fs and y['meta']['mode']!='color-half' or x['meta']['name']<y['meta']['name'] and y in fs)) or (x['meta']['mode'],y['meta']['mode'])==('facade-color','color-half')]
    output(out/'ledger.csv',trail);output(out/'screen.csv',rr);p=drift(rr,fs);put(out/'drift.json',p)
    put(out/'final-proof.json',dict(at=now(),frozen=sha(P/'analysis231.py'),audit=sha(Path(__file__)),files=tree(out)))
    print(p)
if __name__=='__main__':main()
