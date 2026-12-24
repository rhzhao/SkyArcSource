"""Offline signed direction, in-flight overlap and screen efficiency. No device commands."""
from explain import *
from itertools import groupby
from math import isclose

def labels(a):
    if len(set(a))==1:return a[0],a[0],True
    if set(a)=={'A','F'}:ref,new='A','F'
    else:
        require('F' in a and len(set(a))==2 and 'A' not in a,'expected control')
        ref='F'
        new,=set(a)-{'F'}
    return ref,new,a[0]==ref
def oneblock(tag):
    r=load(P/'results'/(tag+'-summary.json'))
    plan=r['plan']
    require(plan==load(P/'results'/(tag+'-intent.json')) and sha(P/'results'/(tag+'-intent.json'))==load(P/'results'/(tag+'-intent.pin'))['sha'],'intent changed')
    require(r['valid'] and not r['issues'] and not r['qualified'] and min(r['gaps'])>=180,'unusable')
    a=plan['arms']
    ref,new,straight=labels(a)
    xs=[load(P/'results'/(n+'.json'))for n in plan['names']]
    require([x['arm']for x in xs]==a and len(a)==4 and a==a[::-1] and [x['record']for x in xs]==r['records'],'names')
    require(all(x['build']==plan['build'] and x['period']==plan['period'] and x['mode']=='nora' and not x['warnings'] for x in xs),'environment')
    order=[0,3,1,2] if straight else [1,2,0,3]
    compare={}
    for area,arr in [('zones',r['zones']),*r['cuts'].items()]:
        for key,v in arr.items():
            lo,hi=[[v['values'][i]for i in order[j:j+2]]for j in (0,2)]
            x,y=mean(lo),mean(hi)
            dx=y-x
            if ref=='F' and new!=ref:require(abs(dx-v['candidate_minus_F'])<1e-7,'direction')
            sign=1 if key.endswith('fps') or key=='worst' else -1
            compare[area+'.'+key]=dict(ref=x,new=y,delta=dx,better=dx*sign,relative=(dx*sign/x*100 if x else None),left=lo,right=hi)
    win=compare['1000.fps']
    local=compare['zones.town_gpu']
    detail=[]
    for x in xs:detail+=sections(x['name'])
    town=[v for v in detail if v['zone']=='town']
    notices=list(r['secondary'])
    if r['meter_drift']:notices+=['标尺跨组漂移 '+'、'.join(r['meter_drift'])]
    for k in ('pre','post'):
        if r[k]['inner']:notices.append(('前' if k=='pre' else '后')+'标尺内波动 '+'、'.join(r[k]['inner']))
    for k in ('uploads','bytes','planar'):
        if k=='planar':
            if not all(i[k]==i['rows']for i in town):notices.append('老城平面反射帧未满')
        elif len({i[k]for i in town})>1:notices.append('老城流送量不同 '+k)
    flag=local['better']>max(.5,.03*local['ref']) and win['better']>0
    out=dict(tag=tag,stage=plan['round'],build=plan['build'],period=plan['period'],order=a,ref=ref,new=new,heat=xs[0]['heat'][0],battery=xs[0]['battery'][0],link=xs[0]['connection'],records=xs,metrics=compare,gaps=r['gaps'],alerts=notices,over_floor=flag,gate=max(.5,.03*local['ref']),source=sha(P/'results'/(tag+'-summary.json')),detail=detail)
    return out
def brief(t):
    r=oneblock(t)
    print(t,r['build'],r['ref'],r['new'],r['alerts'],r['over_floor'],round(r['gate'],3))
    for k in ('0.fps','1000.fps','1000.p95_ms','1000.p99_ms','1000.worst','zones.town_fps','zones.town_gpu','zones.dome_equal','zones.east_equal'):
        if k in r['metrics']:
            x=r['metrics'][k]
            print(k,' '.join(f'{x[z]:.3f}' for z in ('ref','new','better','relative')))
if __name__=='__main__':
    assert labels(['F','FR','FR','F'])==('F','FR',True)
    assert labels(['FW','F','F','FW'])==('F','FW',False)
    assert labels(['F','A','A','F'])==('A','F',False)
    assert labels(['A','F','F','A'])==('A','F',True)
    assert labels(['F']*4)==('F','F',True)
    for tag in sys.argv[1:]:brief(tag)
