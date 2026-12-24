"""Build an auditable ledger from sealed raw samples. Never infer FPS from GPU time."""
from collect import *
from check_pair import fixed, data
import fixed as photos
import statistics as st
import math
def snapcheck(n):
    c=prov.snap(n)
    a=load(c/'audit.json')
    i=load(P/'device'/f'installed-{n}.json')
    require(a['source']==sha(c/'source.sha256') and sha(c/'spec.json')==a['spec'] and i['review']==sha(c/'allow.json') and a['logs']==prov.controls(n,prov.spec(n)),'audit trail')
    require(sha(c/'audit.json')==i['audit'] and prov.manifest(prov.source(n))==(c/'source.sha256').read_text(),'source altered')
    require(all(sha(P/d)==h for d,h in load(c/'allow.json')['reviews'].items()),'review')
    s=load(P/'device'/f'submitted-{n}.json')
    d=P/'device'/slug(s['attempt'])
    require(i['log']==sha(d/'installer.log') and i['before']==sha(d/'before.json') and i['after']==sha(d/'after.json') and s['exe']==i['input_exe'] and i['build']==n,'receipt')
    return certified(n)
def compare(k,p,base,other,prefix=''):
    l=photos.checked(k,p,base,prefix)
    r=photos.checked(k,p,other,prefix)
    q=photos.diff(l,r)
    out=dict(round=k,build=k+224,period=p,base=base,other=other,heat=l['heat'],heat_new=r['heat'],power=l['battery'],power_new=r['battery'],issues=q['issues'],pixels=q['diff'],same=q['same'],bytes_equal=q['identical_bytes'],prefix=prefix)
    if l['battery'] not in ([1],[2],[3]):out['issues'].append('unknown power')
    out['eligible']=not out['issues'] and out['same']
    for key in ('town','dome','east','route'):
        a,b=[i['gpu'][key] for i in (l,r)]
        out[key]=dict(ref=a,new=b,saved=a-b,pct=100*(a-b)/a,over_min=(a-b)>max(.5,.03*a))
    out.update(init=[l['startup_ms'],r['startup_ms']],rss=[l['peak'],r['peak']],uploads=[l['uploads'],r['uploads']],charge=[l['charged'],r['charged']])
    return out
def freeze(k):
    s=snapcheck(k+224)
    xs=[]
    for p in [0,1]:
        for arm in ['A',*s['arms']]:
            if not (P/'runs'/photos.name(k,p,arm)/'record.json').is_file():
                require(arm in load(P/f'R{k}'/'hold.json')['held'] and arm not in ('A','F'),'unexpected missing')
                continue
            xs.append(compare(k,p,'F',arm))
    file=P/f'R{k}'/'screen.json'
    if file.exists():require(load(file)==xs,'review only')
    else:put(file,xs)
    for x in xs:print(k,x['period'],x['other'],x['heat_new'],x['issues'],x['pixels'],*[round(x[key]['saved'],2) for key in ('town','dome','east','route')])
    return xs
if __name__=='__main__':freeze(int(sys.argv[1]))
