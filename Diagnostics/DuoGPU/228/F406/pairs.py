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
def kindof(ref,new):
    return 'same_code' if ref==new else ('calibration' if (ref,new)==('A','F') else 'candidate')
def metric_info(key,lo,hi,kind):
    x,y=mean(lo),mean(hi)
    dx=y-x
    sign=1 if key.endswith('fps') or key=='worst' else -1
    traffic=key in ('uploads','charged_bytes')
    interpret=kind!='same_code' and not traffic
    return dict(ref=x,new=y,delta=dx,better=dx*sign if interpret else None,relative=dx*sign/x*100 if interpret and x else None,abs_delta=abs(dx),abs_relative=abs(dx/x)*100 if x else None,left=lo,right=hi)
def oneblock(tag):
    r=load(P/'results'/(tag+'-summary.json'))
    plan=r['plan']
    require(plan==load(P/'results'/(tag+'-intent.json')) and sha(P/'results'/(tag+'-intent.json'))==load(P/'results'/(tag+'-intent.pin'))['sha'],'intent changed')
    require(r['valid'] and not r['issues'] and not r['qualified'] and min(r['gaps'])>=180,'unusable')
    a=plan['arms']
    ref,new,straight=labels(a)
    kind=kindof(ref,new)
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
            compare[area+'.'+key]=metric_info(key,lo,hi,kind)
    win=compare['1000.fps']
    local=compare['zones.town_gpu']
    detail=[]
    for x in xs:detail+=sections(x['name'])
    town=[v for v in detail if v['zone']=='town']
    names={'different quick heat':'标尺与实飞热状态不同','drift p99_ms':'首尾 P99 帧时漂移','drift worst':'首尾最慢秒帧数漂移','drift p95_ms':'首尾 P95 帧时漂移'}
    notices=[names.get(m,m.replace('coverage ','窗口未覆盖 '))for m in r['secondary']]
    if r['meter_drift']:notices+=['组前后标尺漂移 '+'、'.join(r['meter_drift'])]
    for k in ('pre','post'):
        if r[k]['inner']:notices.append(('前' if k=='pre' else '后')+'标尺内波动 '+'、'.join(r[k]['inner']))
    for k in ('uploads','bytes','planar'):
        if k=='planar':
            if not all(i[k]==i['rows']for i in town):notices.append('老城平面反射帧未满')
        elif len({i[k]for i in town})>1:notices.append('老城流送量不同 '+k)
    speed=kind=='candidate' and local['better']>max(.5,.03*local['ref']) and win['better']>0
    tail_ok=(compare['1000.p99_ms']['delta']<=0 and compare['1000.worst']['delta']>=0) if kind=='candidate' else None
    comparable=all(len({h[key] for h in town})==1 for key in ('uploads','bytes')) and all(z['planar']==z['rows']for z in town)
    if not comparable:notices.append('老城输入负载未配平，只作观察')
    flag=bool(speed and tail_ok and comparable)
    if kind!='same_code':
        if any(compare[q+'.fps']['delta']*win['delta']<0 for q in ['0','500','2000']):notices.append('截点改变后 FPS 收益方向变化')
        if win['better']*local['better']<0:notices.append('老城 GPU 与持续 FPS 的改善方向相反')
        if compare['1000.p99_ms']['delta']>0:notices.append('P99 帧时变长')
        if compare['1000.worst']['delta']<0:notices.append('最慢一秒平均帧数减少')
        if any(v*win['delta']<0 for v in [hi-lo for hi,lo in zip(win['right'],win['left'])]):notices.append('两侧 FPS 方向不一致')
    else:notices.append('同码仅记录绝对波动，单组不足以估计噪声范围')
    out=dict(tag=tag,kind=kind,matched_streaming=comparable,speed_floor=bool(speed),tail_no_decline=tail_ok,stage=plan['round'],build=plan['build'],period=plan['period'],order=a,ref=ref,new=new,heat=xs[0]['heat'][0],battery=xs[0]['battery'][0],link=xs[0]['connection'],records=xs,metrics=compare,gaps=r['gaps'],alerts=notices,over_floor=flag,gate=max(.5,.03*local['ref']),source=sha(P/'results'/(tag+'-summary.json')),detail=detail)
    return out
def brief(t):
    r=oneblock(t)
    print(t,r['build'],r['ref'],r['new'],r['alerts'],r['over_floor'],round(r['gate'],3))
    for k in ('0.fps','1000.fps','1000.p95_ms','1000.p99_ms','1000.worst','zones.town_fps','zones.town_gpu','zones.dome_equal','zones.east_equal'):
        if k in r['metrics']:
            x=r['metrics'][k]
            measures=('ref','new','abs_delta','abs_relative') if r['kind']=='same_code' else ('ref','new','better','relative')
            print(k, '绝对波动' if r['kind']=='same_code' else '比较', ' '.join(f'{x[z]:.3f}' if x[z] is not None else 'NA' for z in measures))
if __name__=='__main__':
    assert labels(['F','FR','FR','F'])==('F','FR',True)
    assert labels(['FW','F','F','FW'])==('F','FW',False)
    assert labels(['F','A','A','F'])==('A','F',False)
    assert labels(['A','F','F','A'])==('A','F',True)
    assert labels(['F']*4)==('F','F',True)
    for tag in sys.argv[1:]:brief(tag)
