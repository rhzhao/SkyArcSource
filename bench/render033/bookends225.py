"""Audit every baseline meter sample and the pre-launch heat checks. Never adjust a timing result."""
from score225 import *
from datetime import datetime
import runpy
validate_meter=runpy.run_path(str(W/'platform/Apple/duo-meter-export.py'))['validate']
def limit(t):return max(.05,.2*t)
def meters():
    checks=[];metrics=[];deltas=[]
    phone=load(devroot/'receipt.json')['device']
    controls=defaultdict(dict)
    proofs={}
    for d in sorted((H/'climate').glob('*')):
        if not (d/'result.json').is_file():continue
        r=load(d/'result.json')
        hashes=tree(d);del hashes['result.json']
        require(hashes==r['hashes'],'meter changed '+d.name)
        for end in ('before','after'):
            m=load(d/(end+'.json'))
            require(m['matched'] and m['transport']=='wired' and all(m[k]==phone[k]for k in ('devicePin','app','product','osBuild')),'wrong phone')
        meta=load(d/'run.json')
        mode=meta['mode']
        require(meta['package']==sha(cert) and validate_meter(d/'data',meta['run'],225,mode)==r['check'],'meter reproduction')
        result=load(d/'data/checks.json')
        dev=load(d/'data/device.json')
        values=rows(d/'data/meter.csv')
        require(mode in ('quick','cancel')and r['check']['expected'] and r['heat']==sorted(set([dev['thermal0'],dev['thermal1']])),'meter incomplete')
        match=re.fullmatch(r'((?:time|pass)[12][01]-[a-z][a-z0-9]*-(?:test|null)-(?:ABBA|BAAB))-(pre|post|[1234])-\d+-[0-9a-f]{4}',d.name)
        block,name=match.groups() if match else ('camera',d.name.rsplit('-',2)[0])
        require(mode=='cancel' or name in ('pre','post'),'unexpected meter')
        scope=dict(block=block,position=name,run=meta['run'],folder=d.name,mode=mode,started=meta['start'],finished=r['at'])
        checks.append(dict(**scope,heat=flat(r['heat']),submitted=result['submitted'],completed=result['completed'],live=result['live'],errors=result['errors'],valid=result['valid'],drift=result['drift'],reasons=flat(result['drift_reasons']),seal=result['seal_after'],sha=sha(d/'result.json')))
        require(result['submitted']==result['completed']and result['errors']==result['live']==0,'open resources')
        if block!='camera':
            require((block,name)not in proofs,'duplicate meter')
            proofs[(block,name)]=checks[-1]
        if mode=='cancel':continue
        samples=result['samples']
        require(not result['dvfs_guard'] and len(samples)==133 and len(values)==len(result['tests'])==12 and result['valid']==48,'quick protocol')
        for i,(a,label) in enumerate(zip(result['tests'],values),1):
            key=a['test']
            z=[s for s in samples if s['block']==key and s['role']in('before','sample','after')]
            require([s['role']for s in z]==['before']*3+['sample']*4+['after']*3 and key==label['test']and a['checks']==a['valid']==4,'meter phase')
            times=[s['gpu_ms']for s in z]
            before=median(times[:3]);after=median(times[-3:])
            value=median(times[3:7]);p95=max(times[3:7])
            for k,v in [('control_before_ms',before),('control_after_ms',after),('gpu_median_ms',value),('gpu_p95_ms',p95)]:
                require(abs(v-a[k])<1e-8 and abs(v-float(label[k]))<1e-8,'record mismatch')
            require((abs(after-before)>limit(before))==a['control_drift'],'drift verdict')
            require(not a['drift_incomplete'] and a['drift']==(a['control_drift']or a['thermal_drift']or a['run_thermal_drift']),'unaccounted warning')
            metrics.append(dict(**scope,rank=i,test=key,median_ms=value,p95_ms=p95,before_ms=before,after_ms=after,limit_ms=limit(before),drift=a['drift'],reason=a['drift_class'],t0=a['thermal0'],t1=a['thermal1']))
            controls[block].setdefault(name,{})[key]=value
    for g,both in controls.items():
        if set(both)!={'pre','post'}:continue
        require(both['pre'].keys()==both['post'].keys(),'control rows')
        for k,a in both['pre'].items():
            z=both['post'][k]
            deltas.append(dict(block=g,test=k,pre_ms=a,post_ms=z,limit_ms=limit(a),change_ms=z-a,warning=abs(z-a)>limit(a)))
    rests=[]
    for p in sorted((H/'tests/series').glob('*.json')):
        plan=load(p)
        g=plan['block']
        require(sha(Z/'test-plan.md')==plan['plan'],'plan mismatch')
        after=None
        for num in '1234':
            paths=list(nr.glob(g+'-'+num+'?'))
            if not paths or not (paths[0]/'acquisition.json').exists():continue
            require(len(paths)==1,'duplicate take')
            d=paths[0]
            h=proofs[(g,num)]
            seconds=0 if after is None else datetime.fromisoformat(h['started']).timestamp()-after
            require(not after or seconds>=plan['pause']-.01,'pause too short')
            run=load(d/'run.json');require(datetime.fromisoformat(h['finished']).timestamp()<=run['start'],'late heat check')
            after=datetime.fromisoformat(load(d/'acquisition.json')['at']).timestamp()
            rests.append(dict(block=g,position=num,folder=d.name,required_s=plan['pause'],actual_s=seconds if num!='1' else None,check_heat=h['heat'],check_run=h['run'],flight_run=run['run'],elapsed_s=after-run['start'],preflight_meter_s=run['start']-datetime.fromisoformat(h['started']).timestamp()))
    return {'meters':checks,'meter-controls':metrics,'meter-pairs':deltas,'rest':rests}
if __name__=='__main__':
    data=meters()
    print({k:len(v)for k,v in data.items()},'internal warnings',sum(x['drift']for x in data['meter-controls']),'pair warnings',sum(x['warning']for x in data['meter-pairs']))
    if 'export'in sys.argv:
        for k,v in data.items():c.output(L/(k+'.csv'),v)
