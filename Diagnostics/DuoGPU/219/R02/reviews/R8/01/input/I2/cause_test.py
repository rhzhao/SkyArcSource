"""R8 device-edge and raw file controls. Only local synthetic archives and sealed 221."""
from copy import deepcopy
import json,tempfile
from pathlib import Path
from unittest.mock import patch as mock
import cause as C
from transfer_test import run_case,MAN,M,HERE
from r5_test import fixture,reject
from patch import D
import map_test as T

LAUNCH='12'*16


def row(events,kind):
    return next(e for e in events if e['event']==kind and
                (kind=='ready' or e.get('map') is True and e['serial']==1))


def attach(meta,ev,key=LAUNCH):
    for e in ev:
        e['launch']=key
    ev[-1].update(build_count=1,cause_bad=False)
    def node(n,p):
        return dict(id=n,parent=p,launch=key,gen=1)
    ready=row(ev,'ready')
    first=next(e for e in ev if e['event']=='frame')
    f=row(ev,'frame')
    lab=ready['lab']
    order=(0,1,4,2,3)
    roster=dict(gen=1,instances=[dict(seq=i,library=lib,sha=C.R.BASE[lib]) for i,lib in enumerate(order,1)])
    ready['cause_build']=dict(node(1,None),run=meta['run'],entry=meta['entry'],build=meta['build'],
                              seal=lab['seal'],roster=roster)
    ready['cause_installed']=dict(node(2,1),clock='ca_mach_seconds',installed_s=2.1)
    def edge(n,p,frame=f):
        fields=('epoch','serial','drawable_id','settle_epoch','map','library')
        return dict(node(n,p),program=order.index(frame['library'])+1,**{k:frame[k] for k in fields})
    first['cause_first']=edge(7,2,first)
    f.update(cause_encoded=edge(3,2),cause_committed=edge(4,3))
    row(ev,'complete')['cause_complete']=edge(5,3)
    row(ev,'present')['cause_present']=edge(6,3)
    return meta,ev


def direct(entry):
    meta,src=attach(*fixture(entry))
    seal=row(src,'ready')['lab']['seal']
    def check(stream):
        rows=[C.parse(json.dumps(e).encode()) for e in stream]
        return C.match(rows,meta,seal,dict(schema=3,launch=LAUNCH))
    good=check(src)
    assert good['first_submission']['map']==(entry=='cold')
    stream=deepcopy(src)
    p,d=row(stream,'present'),row(stream,'complete')
    a,b=p['seq'],d['seq']
    stream[a],stream[b]=d,p
    d['seq'],p['seq']=a,b
    assert check(stream)==good
    def nodes(ev):
        return {k:v for e in ev for k,v in e.items() if k.startswith('cause_') and type(v) is dict}
    count=0
    for name in nodes(src):
        for fault in ('missing','duplicate','cross','gen','parent','id','type'):
            ev=deepcopy(src)
            n=nodes(ev)[name]
            if fault=='missing':
                del next(e for e in ev if name in e)[name]
            elif fault=='duplicate': ev[0][name]=n
            elif fault=='cross': n['launch']='98'*16
            elif fault=='gen': n['gen']=2
            elif fault=='parent': n['parent']=True
            elif fault=='type': n['gen']=True
            else: n['id']=0
            reject(check,ev)
            count+=1
    for kind,k,v in [('complete','status',5),('complete','gpu_start_s',0),('complete','gpu_start_s',None),
                     ('complete','gpu_end_s',5),('present','present_s',0),('present','drawable_id',0),
                     ('frame','w',1),('frame','rt',False),('frame','fx',False),('frame','library',2),
                     ('frame','preview',True),('frame','serial',2),('ready','launch','34'*16)]:
        ev=deepcopy(src)
        row(ev,kind)[k]=v
        reject(check,ev)
        count+=1
    for fault in ('program','gen','both','roster','clock','tamper','overlap','lost','replacement','extra',
                  'seal','serial','bad','wrong-start','duplicate','missing','early','stale','slot','type','rewrite-list','wrong-lib','partial-roster','swapped','wrong-instance'):
        ev=deepcopy(src)
        n=nodes(ev)
        root=n['cause_build']
        if fault=='program':
            for node in n.values():
                if 'program' in node: node['program']=52
        elif fault in ('gen','both'):
            for node in n.values(): node['gen']=2
            if fault=='both':
                root['roster']['gen']=2
                ev[-1]['build_count']=2
        elif fault=='rewrite-list':
            for item in root['roster']['instances']: item['seq']+=50
            for node in n.values():
                if 'program' in node: node['program']+=50
        elif fault=='wrong-lib':
            for node in n.values():
                if 'program' in node: node['program']=3
        elif fault=='wrong-instance':
            root['roster']['instances'][2].update(library=1,sha=C.R.BASE[1])
            for node in n.values():
                if 'program' in node: node['program']=3
        elif fault=='partial-roster': root['roster']['instances'].pop()
        elif fault=='swapped': root['roster']['instances'].reverse()
        elif fault=='roster': root['roster']['instances'].append(root['roster']['instances'][1])
        elif fault=='tamper': root['roster']['instances'][1]['sha']='0'*64
        elif fault=='clock': n['cause_installed']['clock']='unknown'
        elif fault=='early': n['cause_installed']['installed_s']=1
        elif fault=='overlap': ev[-1]['build_count']=2
        elif fault=='lost': ev.insert(1,dict(ev[0],event='skip',reason='drawable',seq=1))
        elif fault=='replacement': ev.remove(row(ev,'present'))
        elif fault=='extra': ev.append(row(ev,'complete'))
        elif fault=='seal': root['seal']='a'*16
        elif fault=='serial': n['cause_first']['serial']=2
        elif fault=='bad': ev[-1]['cause_bad']=True
        elif fault=='wrong-start': n['cause_first']['map']=entry!='cold'
        elif fault=='duplicate': ev.append(row(ev,'ready'))
        elif fault=='missing': root['roster']['instances']=[]
        elif fault=='stale': n['cause_present']['settle_epoch']+=1
        elif fault=='slot': n['cause_complete']['epoch']+=1
        else: n['cause_committed']['program']=True
        reject(check,ev)
        count+=1
    print(entry,'device node mutations rejected',count,'both callback orders OK')
    if entry=='flight':
        # Same program in flight and map still cannot prove display of flight #1.
        ev=deepcopy(src)
        for e in ev:
            if e['event']=='frame' and not e['map']: e['library']=1
        nodes(ev)['cause_first'].update(program=2,library=1)
        assert check(ev)['first_submission']['map'] is False
    ev=deepcopy(src)
    ev[-1-3].update(charged_bytes=42,allocated_bytes=90)
    assert C.allocation(ev)[-1]['upload_without_growth']


def create(d,entry,key,code=0,nested=False,mutate=None):
    raw=T.device_pair
    def pair(meta,ev,dest):
        raw(meta,ev,dest)
        path=dest/'device'/M['COMMIT']
        marker=json.loads(path.read_text())
        marker.update(schema=3,launch=key)
        path.write_text(json.dumps(marker))
    def setup(kind):
        meta,ev=attach(*fixture(kind),key=key)
        if mutate: mutate(ev)
        return meta,ev
    d.mkdir()
    with mock('transfer_test.fixture',side_effect=setup),mock.object(T,'device_pair',side_effect=pair):
        run_case(d,nested,code,entry=entry)
    return C.analyze(d)


def exercise():
    for entry in ('flight','cold'):
        direct(entry)
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        folder=Path(tmp)
        (folder/'manifest').write_bytes(MAN)
        f,c=folder/'flight',folder/'cold'
        results=[create(f,'flight',LAUNCH),create(c,'cold','ab'*16,nested=True)]
        for result in results:
            assert result['trace'] and result['first_map']=='chain_consistent_only',result
            assert not result['acceptance'] and not result['flight_eligible'] and result['residency']=='unproven'
            assert (result['startup_display']=='unproven')==(result['entry']=='flight')
        (HERE/'evidence/cause_synthetic.json').write_text(json.dumps(results,indent=2)+'\n')
        assert M['pair'](f,c)['status']=='paired'
        dup=folder/'dup'
        create(dup,'cold',LAUNCH)
        reject(M['pair'],f,dup)
        assert not create(folder/'failed','flight','34'*16,9)['trace']
        assert not create(folder/'wrong','cold','23'*16,mutate=lambda e:row(e,'present')['cause_present'].update(parent=1))['trace']
        legacy=folder/'legacy'
        legacy.mkdir()
        run_case(legacy,False,0,entry='cold')
        assert not C.analyze(legacy)['trace']
        reject(M['pair'],f,legacy)
        # An intact old commitment plus console-only credentials never supplies edges.
        log=legacy/'launch.log'
        log.write_bytes(log.read_bytes()+b'DuoCause219 {}\n'*6)
        metadata=json.loads((legacy/'run.json').read_text())
        (legacy/'complete.json').unlink()
        for file,body in M['replay'](legacy,metadata)[1].items(): M['save'](legacy,file,body)
        M['seal_result'](legacy,metadata)
        assert C.analyze(legacy)['trace'] is None
        marker=c/'device/map-cold'/M['COMMIT']
        before=marker.read_text()
        for val in (LAUNCH,'0'*32,None):
            marker.write_text(json.dumps(dict(json.loads(before),launch=val)))
            reject(M['check_pair'],c,json.loads((c/'run.json').read_text()))
        marker.write_text(before)
        print('Flat and nested, duplicate startup, mixed v2/v3, tampered marker, console-only credentials, bad parent and exit checked')
    history={p.parent.name:C.analyze(p) for p in C.R.scan(D/'frames/b221/map')}
    assert len(history)==8 and all(x['trace'] is None and not x['acceptance'] for x in history.values())
    print('Historical allocation rows by sealed archive only', {k:len(v['allocation']) for k,v in history.items()})
    assert not history['cmpMap3']['allocation']
    (HERE/'evidence/cause_legacy.json').write_text(json.dumps(history,indent=2)+'\n')
    print('All eight sealed 221 map records retain original failure. No installed or causal evidence inferred.')


if __name__=='__main__':
    exercise()
