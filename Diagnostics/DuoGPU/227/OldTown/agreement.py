"""Independent checks of measured group identity and time window attribution."""
from analyze import *
from collections import Counter
def verify():
    seen=set()
    checks=[]
    for name in names:
        path=P/'runs'/name
        app=load(path/'data/nora219.json')
        lab=app['lab']
        device=load(path/'before.json')
        launch=(path/'launch.log').read_text()
        label=app['run']
        require(label not in seen and len([s for s in launch.splitlines() if s.startswith('Duo start mode=nora run='+label+' ')])==1,'reused')
        seen.add(label)
        log=next(s for s in launch.splitlines() if s.startswith('Duo219 requested='))
        require(f"requested={name[-1]} actual={name[-1]} " in log and f"daylight={name[-1]}:{lab['libs']['daylight']['sha256']}" in log,'wrong library receipt')
        require('Duo219 stale' not in launch and 'S07Library' not in launch and 'S07GPU' not in launch,'disallowed mode')
        spec=load(path/'spec.json')
        require(spec['args']==['--quality','1','--duo','nora','--run',label,'--only-period','0','--experiment219',name[-1]],'diagnostic flags')
        c,=(P/'device').glob('pre-'+name+'-*')
        prec=load(c/'checked.json')
        require(prec['proof']['expected'] and prec['heat']<2 and prec['mode']=='cancel','failed pretrial')
        checks.append(dict(name=name,preflight=prec['heat'],launch=spec['at'],end=load(path/'after.json')['at'],model=app['model'],os=app['os'],id_hash=sha(path/'spec.json'),rt=lab['rt'],run=label,rt_triangles=5038538,lib=lab['libs']['daylight']['sha256']))
    require(len({x['os'] for x in checks})==len({x['rt'] for x in checks})==1,'platform mismatch')
    for l,r in zip(checks,checks[1:]):
        gap=(datetime.datetime.fromisoformat(r['launch'])-datetime.datetime.fromisoformat(l['end'])).total_seconds()
        require(gap>=180,'too soon')
    output(P/'results/identity.csv',checks)
if __name__=='__main__':verify()
