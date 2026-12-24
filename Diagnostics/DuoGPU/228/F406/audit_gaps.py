"""Require a closed, consecutive meter/flight sequence, even when replaced photos have moved."""
from collect import *
from group import when,meter_meta

def closed_events(cutoff=None):
    events=[]
    for prefix in ('runs/*','R*/rejected/*','device/*'):
        for folder in {f.parent for key in ('before','after') for f in P.glob(prefix+'/'+key+'.json')}:
            b=folder/'before.json';end=folder/'after.json'
            require(b.is_file(),'missing start '+folder.name)
            v=when(b)
            if cutoff is not None and v>cutoff:continue
            require(end.is_file(),'unfinished attempt '+folder.name)
            w=when(end)
            require(0<v<=w,'timestamp')
            events.append((v,w,folder))
    return sorted(events)
def latest_end():
    return max((end for start,end,folder in closed_events()),default=0)
def sequence(events,expected):
    idx,=[j for j,r in enumerate(events) if r[2]==expected[0]]
    block=events[idx:idx+len(expected)]
    require(len(expected)==10 and [q[2] for q in block]==expected,'missing or interleaved action')
    require(all(a[1]<=b[0]for a,b in zip(block,block[1:])),'overlapping action')
    require(all(x[1]<=block[0][0]for x in events[:idx]),'earlier process overlaps')
    require(idx+len(block)==len(events) or events[idx+len(block)][0]>=block[-1][1],'later process overlaps')
    return idx
def history(tags):
    rows_out=[]
    for tag in tags:
        summary=load(P/'results'/(tag+'-summary.json'))
        require(summary['valid'],'not accepted')
        plan=summary['plan']
        names=plan['names'];build=plan['build']
        t0,_,first=meter_meta(tag+'-begin','quick',build)
        _,t1,last=meter_meta(tag+'-end','quick',build)
        events=closed_events(t1)
        expected=[first]
        for n in names:
            expected.extend((meter_meta('pre-'+n,'cancel',build)[2],P/'runs'/n))
        expected.append(last)
        start=sequence(events,expected)
        required=max(180,plan.get('cooldown_sec',180))
        if 'wrapper_sha' in plan:
            require(any(p.is_file() and sha(p)==plan['wrapper_sha'] for p in (P/'closed_group.py',P/'round6.py',P/'coolgroup.py',P/'review/summary-revised/coolgroup.py')),'cooldown version')
        for i,off in enumerate([0,3,5,7]):
            j=start+off
            require(j>0,'no predecessor')
            action,_,root=events[j];_,end,prev=events[j-1]
            require(end==max(e[1]for e in events[:j]) and action-end>=required,'full cooldown')
            if i:require(prev.name==names[i-1],'concurrent use')
            rows_out.append(dict(group=tag,take=i+1,previous=prev.name,required_sec=required,before='pre-'+names[i] if i else tag+'-begin',gap_sec=round(action-end,5),previous_end=load(prev/'after.json')['at'],start=load(root/'before.json')['at']))
    return rows_out
if __name__=='__main__':
    for x in history(sys.argv[1:]):print(x['group'],x['take'],x['previous'],x['gap_sec'])
