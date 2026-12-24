"""Check irreplaceable temporal order from all observations including retained photos."""
from collect import *
from group import when,meter_meta
def history(tags):
    events=[]
    for glob in ('runs/*/before.json','R*/rejected/*/before.json','device/*/before.json'):
        for f in P.glob(glob):
            require(f.with_name('after.json').exists(), 'unfinished attempt '+f.parent.name)
    for f in list(P.glob('runs/*/after.json'))+list(P.glob('R*/rejected/*/after.json'))+list(P.glob('device/*/after.json')):
        b=f.with_name('before.json')
        require(b.exists(),'start')
        v,w=when(b),when(f)
        require(0<v<w,'timestamp')
        events.append((v,w,f.parent))
    events.sort()
    rows_out=[]
    for tag in tags:
        summary=load(P/'results'/(tag+'-summary.json'))
        require(summary['valid'],'not accepted')
        names=summary['plan']['names']
        groups=[(tag+'-begin','quick')]+[('pre-'+n,'cancel')for n in names[1:]]
        for i,(label,mode) in enumerate(groups):
            t0,_,root=meter_meta(label,mode,summary['plan']['build'])
            j,=[k for k,e in enumerate(events) if e[2]==root]
            require(j>0,'no predecessor')
            _,end,prev=events[j-1]
            required=max(180,summary['plan'].get('cooldown_sec',180))
            require(end==max(e[1]for e in events[:j]) and t0-end>=required,'full cooldown')
            if i:require(prev.name==names[i-1],'concurrent use')
            rows_out.append(dict(group=tag,take=i+1,previous=prev.name,required_sec=required,before=label,gap_sec=round(t0-end,5),previous_end=load(prev/'after.json')['at'],start=load(root/'before.json')['at']))
    return rows_out
if __name__=='__main__':
    for x in history(sys.argv[1:]):print(x['group'],x['take'],x['previous'],x['gap_sec'])
