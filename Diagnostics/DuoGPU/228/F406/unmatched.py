"""Record a missing series only when every existing attempt has failed."""
from collect import *
from disposition import excluded
def mark(k,note,why):
    base=P/f'R{k}';rel=base/'no-score.json'
    obs=[f for f in (P/'results').glob('*-intent.json') if load(f)['round']==k]
    names={load(a)['tag']for a in obs}
    bad=sorted(base.glob('rejected/*-group.json'))
    require(len(names)>0 and names=={load(f)['group'] for f in bad} and len(names)==len(bad),'open groups')
    require(not rel.exists() and all(not (P/'results'/(n+'-summary.json')).exists() or not load(P/'results'/(n+'-summary.json'))['valid'] for n in names),'valid block')
    ex=excluded(k)
    require(all(r['source'] for r in ex),'source')
    put(rel,dict(build=k+224,round=k,why=why,brief=note,at=now(),attempts={f.name:sha(f) for f in bad}))
    print('not enough valid data',sorted(names))
if __name__=='__main__':
    mark(int(sys.argv[1]),sys.argv[2],sys.argv[3])
