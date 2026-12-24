from score3 import *
from verify_fixed import confirm
def meter(tag):
    d,=list((P/'device').glob(tag+'-*'))
    m=load(d/'checked.json')
    v=m['proof']
    require(m['mode']=='quick' and v['expected'] and not v['errors'] and v['submitted']==v['completed'] and v['valid']==48,'meter')
    for name,h in v['sha256'].items():require(sha(d/'data'/name)==h,'control data changed')
    tests=rows(d/'data/meter.csv')
    require(len(tests)==12 and all(int(x['valid'])==4 and not int(x['missed_timestamps']) for x in tests),'incomplete')
    return dict(heat=m['heat'],inner=[r['test'] for r in tests if r['drift']=='true'],times={r['test']:float(r['gpu_median_ms']) for r in tests},seal=load(d/'data/checks.json')['seal_after'])
def summarize(group):
    require(len(group)==4 and [r['arm'] for r in group]==list('AFFA') and [r['name'] for r in group]==list(names),'group order')
    issues=[]
    for key in ['heat','battery','connection','period','mode']:
        if any(r[key]!=group[0][key] for r in group):issues.append(key)
    for r in group:
        if len(r['heat'])!=1 or max(r['heat'])>=2 or r['battery'] not in ([1],[2],[3]) or r['warnings']:issues.append('invalid '+r['name'])
    for metric in ('fps','p99_ms','worst'):
        a,b=[r['cuts'][2][metric] for r in [group[0],group[3]]]
        if not a or abs(b/a-1)>=.10:issues.append('A drift '+metric)
    def measure(k,v):
        left=st.fmean([v[0],v[3]])
        right=st.fmean(v[1:3])
        return dict(metric=k,values=v,A=left,F=right,diff=right-left,pct=(right/left-1)*100 if left else None)
    out=dict(comparable=not issues,issues=issues,cuts={},zones={},qualified=False)
    for j,c in enumerate(sw.CUTS):
        out['cuts'][str(c)]={k:measure(k,[r['cuts'][j][k] for r in group]) for k in 'fps p95_ms p99_ms worst longest_ms uploads charged_bytes gpu_p50_ms'.split()}
    for k in 'town_gpu town_fps dome_gpu dome_equal east_gpu east_equal'.split():
        v=[r[k] for r in group]
        if None not in v:out['zones'][k]=measure(k,v)
    return out
if __name__=='__main__':
    confirm()
    records=[one(n) for n in names]
    for name,r in zip(names,records):require(r==load(P/'results'/(name+'.json')),'source drift')
    out=summarize(records)
    for key,value in [('heat',[2]),('battery',[0]),('connection','unstable')]:
        z=records.copy();z[1]=dict(z[1],**{key:value})
        require(not summarize(z)['comparable'],'bad negative '+key)
    pre,post=meter('begin'),meter('end')
    require(pre['seal']==post['seal'] and pre['times'].keys()==post['times'].keys(),'meter config')
    warning=[k for k,v in pre['times'].items() if abs(post['times'][k]-v)>max(.05,.2*v)]
    out.update(pre=pre,post=post,cross_drift=warning)
    print('group issues',out['issues'],'control',warning,pre['inner'],post['inner'])
    put(P/'results/summary.json',out)
    output(P/'results/windows.csv',({**{k:r[k] for k in 'name arm heat battery rows preroll town_gpu town_fps dome_equal east_equal'.split()},**s} for r in records for s in r['cuts']))
