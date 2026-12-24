"""Causal chain unit cases plus sealed synthetic and legacy runs, no GPU access."""
import copy,json,tempfile
from pathlib import Path
import cause as C
from transfer_test import run_case,MAN,M,HERE
from r5_test import fixture,reject
from patch import D


def nodes(events,run):
    f=next(r for r in events if r['event']=='frame' and r['map'])
    def callback(name):
        return next(r['seq'] for r in events if r['event']==name and r['map'] and r['serial']==1)
    identity={k:f[k] for k in ('library','epoch','serial','drawable_id','settle_epoch')}
    identity.update(program=51,frame_seq=f['seq'])
    rows=[]
    for i,(name,parent) in enumerate(C.PARENTS.items(),1):
        p=next((r['id'] for r in rows if r['kind']==parent),None)
        row=dict(kind=name,id=10*i,gen=13,run=run,schema=1,parent=p)
        if name=='build':
            row['seal']=next(r['lab']['seal'] for r in events if r['event']=='ready')
        elif name=='installed':
            row.update(clock='ca_mach_seconds',installed_s=3)
        else:
            row.update(identity)
            if name in ('complete','present'):
                row['callback_seq']=callback(name)
        rows.append(row)
    return rows


def exercise():
    meta,ev=fixture()
    run=meta['run']
    events=[C.parse(json.dumps(e).encode()) for e in ev]
    src=nodes(events,run)
    seal=src[0]['seal']
    def check(rows,stream=events):
        return C.match(rows,run,seal,stream)
    assert check(src)==check(list(reversed(src)))
    for i in range(6):
        reject(check,src[:i]+src[i+1:])
        reject(check,src+[src[i]])
    for slot,key,bad in [(1,'id',10),(0,'parent',0),(0,'seal','bad'),(1,'clock','foreign'),(1,'installed_s',0),
                         (1,'installed_s',67),(1,'installed_s',None),(2,'run','map-other'),(2,'kind','dropped'),
                         (3,'program',52),(4,'parent',10),(4,'gen',12),(4,'epoch',10),
                         (5,'serial',2),(5,'drawable_id',999),(5,'callback_seq',1),(5,'parent',True)]:
        rows=copy.deepcopy(src)
        rows[slot][key]=bad
        reject(check,rows)
    for kind,key,bad in [('complete','status',5),('complete','gpu_start_s',0),('complete','gpu_start_s',None),
                         ('complete','gpu_end_s',5),('present','present_s',0),('present','drawable_id',0)]:
        stream=copy.deepcopy(events)
        next(r for r in stream if r['event']==kind and r['map'] and r['serial']==1)[key]=bad
        reject(check,src,stream)
    reject(check,src,events+[dict(event='skip',reason='drawable',seq=1)])
    dropped=[r for r in events if not (r['event']=='present' and r.get('map') and r['serial']==1)]
    reject(check,src,dropped)
    assert any(r.get('map') and r['event']=='present' and r['serial']==2 for r in dropped)
    stream=copy.deepcopy(events)
    last=next(r for r in stream if r['event']=='frame' and r['map'] and r['serial']==2)
    last.update(charged_bytes=42,allocated_bytes=90)
    assert C.allocation(stream)[-1]['upload_without_growth'] and check(src,stream)==check(src)
    print('Positive and reordered evidence, 12 missing/duplicate node cases, 17 identity/clock mutations, 6 callback mutations, lost drawable and no substitution OK')
    print('Allocation decrease with upload is warning only')
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        folder=Path(tmp)
        (folder/'manifest').write_bytes(MAN)
        for nested in (False,True):
            root=folder/str(nested)
            root.mkdir()
            run_case(root,nested,0)
            assert C.analyze(root)['trace'] is None
            log=root/'launch.log'
            original=log.read_bytes()
            for fault in ('ok','duplicate','torn','foreign'):
                payload=copy.deepcopy(src)
                if fault=='duplicate': payload.append(payload[-1])
                if fault=='foreign': payload[-1]['gen']=12
                text=b''.join(C.PREFIX+json.dumps(x).encode()+b'\n' for x in payload)
                log.write_bytes(original+(text[:-1] if fault=='torn' else text))
                metadata=json.loads((root/'run.json').read_text())
                (root/'complete.json').unlink()
                for file,body in M['replay'](root,metadata)[1].items():
                    M['save'](root,file,body)
                M['seal_result'](root,metadata)
                result=C.analyze(root)
                assert (result['trace'] is not None)==(fault=='ok'),result
                assert not result['acceptance'] and result['residency']=='unproven'
                if fault=='ok' and nested:
                    (HERE/'evidence/cause_synthetic.json').write_text(json.dumps(result,indent=2)+'\n')
            log.write_bytes(original)
            reject(C.analyze,root)
    print('Flat and nested synthetic receipts: absent, complete, extra, truncated and stale cause logs, changed source OK')
    history={p.parent.name:C.analyze(p) for p in C.R.scan(D/'frames/b221/map')}
    assert len(history)==8 and all(x['trace'] is None and not x['acceptance'] for x in history.values())
    print('Historical allocation rows by sealed archive only', {k:len(v['allocation']) for k,v in history.items()})
    assert not history['cmpMap3']['allocation']
    (HERE/'evidence/cause_legacy.json').write_text(json.dumps(history,indent=2)+'\n')
    print('All eight sealed 221 map records retain original failure. No installed or causal evidence inferred.')


if __name__=='__main__':
    exercise()
