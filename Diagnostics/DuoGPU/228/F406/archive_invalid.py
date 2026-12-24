"""Record whole-group ineligibility without moving raw runs used by the cooldown clock."""
from collect import *
from collections import Counter
def rejected(tag,reason):
    plan=load(P/'results'/(slug(tag)+'-intent.json'))
    base=P/f"R{plan['round']}"/'rejected'
    base.mkdir(exist_ok=True)
    dest=base/(tag+'-group.json')
    summary=P/'results'/(tag+'-summary.json')
    require(not summary.exists() or not load(summary)['valid'],'cannot exclude valid group')
    stored={}
    for n in plan['names']:
        path=P/'runs'/n
        if path.exists():
            fs=rows(path/'data'/'flight.csv') if (path/'data'/'flight.csv').exists() else []
            changes=[[f['t'],f['thermal']]for j,f in enumerate(fs) if not j or f['thermal']!=fs[j-1]['thermal']]
            stored[n]=dict(rows=len(fs),record=tree(path),thermal=changes)
    require(not dest.exists() and reason,'overwrite or unknown')
    filenames=[tag+'-intent.json',tag+'-intent.pin',tag+'-summary.json']+[n+tail for n in plan['names'] for tail in ('.json','-e2.json')]
    files={name:sha(P/'results'/name) for name in filenames if (P/'results'/name).is_file()}
    put(dest,dict(group=tag,round=plan['round'],build=plan['build'],rejected_at=now(),why=reason,plan=plan,observed=stored,files=files))
    print('held in place',[(k,v['rows'],v['thermal'])for k,v in stored.items()])
if __name__=='__main__':rejected(*sys.argv[1:])
