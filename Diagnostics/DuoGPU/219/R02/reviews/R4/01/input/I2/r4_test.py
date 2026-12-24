"""Regression cases using immutable inputs, synthetic slots and mock clocks."""
import json
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch as mock
from selftest import M,N,memory,HERE
from map_test import MAP,fixture,log
import entry_diag as entry
import patch


def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,RuntimeError,OSError,KeyError):
        return
    raise AssertionError('Incorrect positive')


def meter():
    roots=sorted((HERE.parent/'I1/tmp').glob('CPU-FIXTURE-*/Documents/SkyTrials'))
    for k in ('coldcancel','coldfail','readycancel','RT','lostledger','quick','lean','lean-bad','lean-stop'):
        path=next(r/('CPU-FIXTURE-'+k) for r in roots if (r/('CPU-FIXTURE-'+k)/'checks.json').exists())
        files={f:(path/f).read_bytes() for f in M['FILES']}
        c=json.loads(files['checks.json'])
        d=json.loads(files['device.json'])
        out=M['validate'](path)
        print(k,'status',out['status'],'expected',out['expected'],'pre_submit',out['pre_submit'],
              'unknown',out['retirement_unknown'],'bound',out['content_bound'],'eligible',out['recovery_eligible'])
        def mutate(allow=False,**changes):
            inputs=dict(files)
            inputs['checks.json']=json.dumps(dict(c,**changes)).encode()
            with memory(inputs):
                if allow:
                    assert M['validate'](HERE)['expected'] is False
                else:
                    reject(M['validate'],HERE)
        mutate(receipt_grace_commands=[1,1])
        if k in ('lean-bad','lean-stop'):
            assert not out['expected'] and out['lean_host'] and not out['recovery_eligible']
            assert out['status']==('failed' if k=='lean-bad' else 'cancelled')
        elif k=='lean':
            assert out['expected'] and not out['recovery_eligible']
            mutate(deferred_verified=False)
            bad=[dict(s,max_abs=1e-4) if s['test']=='alu' else s for s in c['samples']]
            mutate(fixture_audit=dict(c['fixture_audit'],max_abs=1e-4),samples=bad)
            mutate(fixture_audit=dict(c['fixture_audit'],alu_words_checked=1))
            mutate(recovery_requested=True)
        elif k=='quick':
            assert out['expected'] and out['recovery_eligible']
            mutate(content_bound=False)
            tests=json.loads(json.dumps(c['tests']))
            tests[0]['bracket_max_gap_ms']=9e6
            mutate(tests=tests)
            h=dict(c,live=0,app_libraries=d['app_libraries'])
            for bad in ['lean_host','retirement_unknown','pre_submit']:
                a=dict(run=c['run']+'-nora',build=c['build'],lab=d['app_libraries'],
                       meter_handoff=dict(h,**{bad:True}))
                reject(N['check_handoff'],dict(arm='A',mode='nora'),a)
        else:
            assert out['pre_submit']==(k!='lostledger') and out['retirement_unknown']==(k=='lostledger')
            assert not any(out[x] for x in ('expected','submitted','completed','content_bound','recovery_eligible'))
            mutate(content_bound=True)
            mutate(metadata_stable=True)
            mutate(recovery_safe=True)
            mutate(pre_submit=not out['pre_submit'])
            mutate(completed=1)
            if k=='coldcancel':
                old={key:v for key,v in c.items() if key not in (
                      'gap_version','pre_submit','receipt_grace_commands','retirement_unknown')}
                with memory(dict(files,**{'checks.json':json.dumps(old).encode()})):
                    assert not M['validate'](HERE)['expected']
    print('Meter pre-submit, legacy, lost ledger, lean audit, gap, grace and forged handoffs OK')


def terminal():
    meta,ev=fixture()
    ev[1].update(event='invalid',reason='scene failed')
    ev[-1]['stop']='invalid'
    leading=log(ev[:-1])
    text=log(ev)
    assert MAP['terminal'](leading,meta['run']) is None
    assert MAP['terminal'](text[:-1],meta['run']) is None
    assert MAP['terminal'](text,meta['run'])=='invalid'
    for kind,ticks,exited in [('invalid',[0,0,1],False),('end-timeout',[0,0,5],False),
                              ('console-exit',[0,1],True),('host-timeout',[0,180],False)]:
        with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp, mock.object(subprocess,'Popen') as proc, \
             mock('time.monotonic',side_effect=ticks),mock('time.sleep') as sleep, \
             mock.object(Path,'read_bytes',side_effect=[leading.encode(),text.encode()] if kind=='invalid'
                         else [leading.encode()]*2):
            proc.return_value.poll.return_value=1 if exited else None
            assert MAP['record']('fake',meta,Path(tmp))==kind
            if kind=='invalid':
                assert sleep.call_count==1
    meta,ev=fixture()
    anomaly=log(ev).replace('\n','\r\r\n',1)
    rows,errors=MAP['parse'](anomaly,meta['run'])
    assert rows==ev and len(errors)==1 and 'Delimiter' in errors[0]
    gap=log(ev[:5]+ev[6:])
    parsed,issues=MAP['parse'](gap,meta['run'])
    assert parsed==ev[:5]+ev[6:] and len(issues)==1 and 'sequence gap' in issues[0]
    assert MAP['analyze'](meta,gap)[0]['status']=='incomplete'
    assert MAP['analyze'](meta,anomaly)[0]['status']=='incomplete'
    print('Map invalid waits for end, partial end, bounded host/end timeout, exit, CR CR LF evidence OK')


def storage():
    helpers={'duo':lambda:('fake','unit'),'device_build':lambda _:221}
    for trigger in ('run.json','first60.csv','metrics.json'):
        meta,ev=fixture()
        def fake(device,meta,dest):
            (dest/'launch.log').write_text(log(ev))
            return 'idle'
        orig=Path.replace
        seen=[]
        def fault(path,target):
            if target.name==trigger and not seen:
                seen.append(True)
                raise OSError('disk fault '+trigger)
            return orig(path,target)
        with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp,mock.object(Path,'replace',fault), \
             mock.dict(MAP['collect'].__globals__,record=fake):
            dest=Path(tmp)
            stale=dest/'run.json.part'
            stale.write_text('foreign')
            args=(helpers,'fake','unit',meta,dest)
            if trigger=='metrics.json':
                reject(MAP['collect'],*args)
            else:
                assert MAP['collect'](*args)['status']=='incomplete'
            assert list(dest.glob('*.part'))==[stale] and stale.read_text()=='foreign'
            assert json.loads((dest/'run.json').read_text())['stop']=='invalid'
    print('Disk failure before launch, table and metrics commit: no owned .part or false success, foreign .part retained')


def diagnostics():
    root=patch.D/'frames/b221'
    maps=[entry.archive(p) for p in entry.history.scan(root/'map')]
    assert len(maps)==8 and all(m['original']['status']=='incomplete' for m in maps)
    assert sum(len(m['gpu_completed_map_serials']) for m in maps)==16
    assert sum(len(m['zero_present_map_serials']) for m in maps)==12
    assert all(m['final_settled_display']=='unproven' and m['view_evidence']=='vp_unproven' for m in maps)
    for i,m in enumerate(maps,1):
        wire=m['export']['console']
        assert wire['status']==('delimiter_anomaly' if i==3 else 'complete')
        assert wire['missing_seq']==[]
        print('cmpMap'+str(i),m['entry'],m['first_screen'],m['zero_present_map_serials'],
              wire['status'],wire['issues'],m['original']['status'])
    note=entry.nora(root/'timed/balF1/01-A-d0q1')
    frames=note['frames']
    lead=note['identity']['lead_frames']
    assert sum(w['count'] for w in note['windows'].values())==len(frames)
    assert frames[lead-1]['t']<0<=frames[lead]['t']
    assert frames[lead]['inter_frame_gpu_gap_ms']==1000*(frames[lead]['gpu_start_s']-frames[lead-1]['gpu_end_s'])
    assert all(x['gpu_duty_10'] is None or 0<x['gpu_duty_10']<=1.000000001 for x in frames)
    a=entry.load([dict(phase='content_digest',ms=2500,extra='hash_ms=1.002')],[])
    assert a['hash_ms']==1.002 and a['content_digest_mark_ms']==2500
    assert a['renderer_to_ready_ms'] is None
    print('Read-only 221 Nora variable lead, first gap, rolling duty, separate hash mark OK',lead,len(frames))


if __name__=='__main__':
    meter()
    terminal()
    storage()
    diagnostics()
