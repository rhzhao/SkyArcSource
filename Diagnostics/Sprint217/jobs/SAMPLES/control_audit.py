"""Track matched clean and repeat3 control noise. Never extrapolate to counters."""
from probe_audit import D, read, dump, drift, sha, json, median, collections
from statistics import quantiles

def main():
    ledger=[]; inputs=[]; bykey=collections.defaultdict(list); keys={}
    for name in ['AA','BBXvsXBB','Checked']:
        for batch in ['clean','repeat3']:
            p=D/'run'/f'{name}-time-2-{batch}'
            if not (p/'ok').exists():
                print('excluded missing or incomplete',p.name)
                continue
            info=json.loads((p/'inputs.json').read_text())
            inputs.append(dict(job=p.name,inputs=sha(p/'inputs.json'),raw=sha(p/'raw.csv')))
            for side,lib in [('left','control'),('right','sources')]:
                sea=info[side+'_sea']
                token=(info['binary'],info[lib])
                assert keys.setdefault(sea,token)==token
            rows=read(p/'raw.csv')
            assert set(r['id'] for r in rows)==set(info['spec'].split(':')[3].split(','))
            assert len({r['serial'] for r in rows})==len(rows)
            for cam in dict.fromkeys(r['id'] for r in rows):
                matches=[r for r in rows if r['id']==cam]
                assert len(matches)==128
                for n,order in enumerate(['ABBA','BAAB']*2):
                    rr=[r for r in matches if r['rep']==str(n)]
                    assert [r['arm'] for r in rr]==[a for a in order for i in range(8)]
                    assert [r['frame'] for r in rr]==list(map(str,range(3,11)))*4
                    assert all((r['weather'],r['vis'],r['lib'],r['quality'],r['pending'])==('0','0','hardware','2','false') for r in rr)
                    assert all(int(r['sea'])==info[('left' if r['arm']=='A' else 'right')+'_sea'] for r in rr)
                    assert all(r['ms']==rr[0]['ms'] and int(r['slot'])==i//8 for i,r in enumerate(rr))
                    s=[median(float(r['gpu_ms']) for r in rr if r['slot']==str(i)) for i in range(4)]
                    a,b=[median(x for x,t in zip(s,order) if t==arm) for arm in 'AB']
                    heat=''.join(sorted(set(r['heat'] for r in rr)))
                    d=max(drift(s[0],s[3]),drift(s[1],s[2]))
                    item=dict(job=p.name,id=cam,ms=rr[0]['ms'],heat=heat,rep=n,order=order,a=a,b=b,gain=a-b,max_drift=d,valid=int(d<.1 and len(heat)==1))
                    ledger.append(item)
                    if item['valid']:
                        for tag in (batch,'combined'):
                            bykey[(cam,item['ms'],heat,tag,name)].append((item,rr))
    scores=[]
    for (cam,ms,heat,tag,name),pack in bykey.items():
        items=[a for a,b in pack]
        gains=[q['gain'] for q in items]
        ap=[q['a'] for q in items]
        raw=[r for q,rs in pack for r in rs]
        pool=[float(r['gpu_ms']) for r in raw if r['arm']=='A']
        target=[float(r['gpu_ms']) for r in raw if r['arm']=='B']
        aa=bykey.get((cam,ms,heat,tag,'AA' if name=='Checked' else name),[])
        wave=max((abs(q['gain']) for q,rs in aa),default=0)
        gate=max(.5,.03*median(ap),wave)
        coverage=all(len(b)>=3 and {q['order'] for q,rs in b}=={'ABBA','BAAB'} for b in (pack,aa))
        passed=coverage and min(gains)>0 and median(gains)>gate
        scores.append(dict(id=cam,ms=ms,heat=heat,batch=tag,arm=name,n=len(pack),abba=sum(q['order']=='ABBA' for q in items),
                  control_n=len(aa),noise=round(wave,6),threshold=round(gate,6),
                  gain=round(median(gains),6),min_gain=round(min(gains),6),
                  p99A=round(quantiles(pool,n=100,method='inclusive')[98],6),p99B=round(quantiles(target,n=100,method='inclusive')[98],6),
                  status='insufficient' if not coverage else 'control' if name!='Checked' else 'screen_only' if passed else 'noise'))
    dump('control_inputs.csv',inputs)
    dump('control_blocks.csv',ledger)
    dump('control_summary.csv',scores)
    for v in scores:
        if v['id'] in ('27','20','21','28') and v['batch']!='clean':
            print(*v.values())
if __name__=='__main__':main()
