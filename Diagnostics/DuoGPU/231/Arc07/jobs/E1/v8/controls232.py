"""Offline negative controls for the v7 reviews. Every writable path is under E1/v8."""
from copy import deepcopy
from datetime import datetime,timedelta
import json
from pathlib import Path
import runpy
import shutil

import sources232 as src
import fixtures232 as f
import uniforms232 as u
import collect232 as c
import compare232 as compare
from archive_controls import refusal
from sources232 import need

C=f.CLOCK
N=f.N

def clone(folder,parent,case,record=False):
    root=parent/case/folder.name
    f.need_local(root)
    root.parent.mkdir()
    if record:shutil.copytree(folder,root)
    else:shutil.copytree(folder,root,ignore=shutil.ignore_patterns('record.json'))
    need(f.get(root/'spec.json')['synthetic'] is True,'Synthetic controls only')
    return root

def stamp(at):
    return at.isoformat(timespec='microseconds')

def failed(ordinal,at,ended,outcome='failed'):
    return dict(ordinal=ordinal,name=f'ABORT-{ordinal}',at=stamp(at),spec=src.sha(str(ordinal).encode()),
                ended=dict(at=stamp(ended),epoch=ended.timestamp()),outcome=outcome,snapshot_sha256=None)

def clocks(folders,ledger):
    legacy=runpy.run_path(str(src.V7/'chronology232.py'))
    first,second=folders[:2]
    a,b=ledger[:2]
    t=datetime.fromisoformat(b['at'])
    old_entries=[{k:item[k] for k in ('name','spec','at')} for item in (a,
        failed(2,t-timedelta(seconds=10),t-timedelta(seconds=9)),b)]
    old_runs=[]
    for root in (first,second):
        window=legacy['bounds'](*(f.get(root/(k+'.json')) for k in ('before','spec','ended','after')))
        window['debit']=legacy['debit'](root,window,old_entries)
        arc=deepcopy(f.get(root/'record.json')['chronology'])
        arc['controller']=window
        old_runs.append(dict(chronology=arc))
    old=legacy['ordered'](old_runs)
    def inserted(seconds,us=0,outcome='failed'):
        end=t-timedelta(seconds=seconds,microseconds=us)
        return [deepcopy(a),failed(2,end-timedelta(seconds=1),end,outcome),dict(b,ordinal=3)]
    boundary=inserted(180)
    evaluate=lambda entries:C['audit_ledger'](entries,C['seal'](entries))
    ok=evaluate(boundary)
    need(ok['spent']==3 and ok['windows'][2]['idle_before_us']==180000000,'180 s boundary')
    need(evaluate(inserted(180,outcome='aborted'))['spent']==3,'Aborted launch not counted')
    rejects={}
    reject=lambda key,entries,reason:rejects.update({key:refusal(lambda:evaluate(entries),reason)})
    reject('original_three_key_ledger',old_entries,'Malformed')
    reject('failed_start_10s_before_next',inserted(9),'Ledger cooldown')
    reject('failed_gap_179_999999',inserted(180,-1),'Ledger cooldown')
    reject('aborted_gap_179_999999',inserted(180,-1,'aborted'),'Ledger cooldown')
    reject('other_gap_179_999999',inserted(180,-1,'other'),'Ledger cooldown')
    for key,value in [('no_end',None),('no_epoch',dict(at=b['at'])),('empty_end',{}),
                      ('end_after_start_of_next',dict(at=b['at'],epoch=t.timestamp()+.001)),
                      ('wrong_timezone',dict(at=stamp(t).split('-08:00')[0],epoch=t.timestamp())),
                      ('wrong_epoch',dict(at=b['at'],epoch=t.timestamp()-1))]:
        entries=deepcopy(boundary)
        entries[1]['ended']=value
        reject(key,entries,{'end_after_start_of_next':'Ledger cooldown','wrong_timezone':'Missing timezone',
                            'wrong_epoch':'End timestamp'}.get(key,'Malformed'))
    for key,value in [('ordinal',True),('name',a['name']),('spec',a['spec']),
                      ('snapshot_sha256',a['snapshot_sha256']),('outcome','passed')]:
        entries=deepcopy(boundary)
        entries[1][key]=value
        reject('failed_'+key,entries,'Duplicate' if key in ('name','spec') else 'Malformed')
    reject('missing_middle',[boundary[0],boundary[2]],'Malformed')
    reject('empty',[],'Independent')
    many=[failed(k,t+timedelta(seconds=181*k),t+timedelta(seconds=181*k+1)) for k in range(1,22)]
    need(evaluate(many[:20])['spent']==20,'20 launch upper boundary')
    reject('attempt_21',many,'Independent')
    reject('closed_tail_without_end',ledger+[dict(many[3],ended=None)],'Malformed')
    unknown=ledger+[dict(many[3],ended=None)]
    try:evaluate(unknown)
    except C['RejectedLedger'] as error:
        need(error.reported_starts==4 and not error.remaining_verified and not error.grant_timing,
             'Unclosed attempt count discarded')
        reported=error.reported_starts
    else:raise ValueError('Unclosed launch accepted')
    rejects['tampered_ledger']=refusal(lambda:C['audit_ledger'](inserted(181),C['seal'](boundary)),'Unpinned')
    rejects['missing_snapshot_pin']=refusal(lambda:C['audit_ledger'](boundary,None),'Unpinned')
    wall=C['bounds'](*(f.get(first/(k+'.json')) for k in ('before','spec','ended','after')))
    def bad_selected(**change):
        changed=[dict(a,**change),b]
        C['debit'](first,wall,changed,C['seal'](changed))
    rejects['wrong_spec']=refusal(lambda:bad_selected(spec='e'*64),'spec mismatch')
    rejects['selected_failed']=refusal(lambda:bad_selected(outcome='failed',snapshot_sha256=None),'Unsuccessful')
    rejects['wrong_end']=refusal(lambda:bad_selected(ended=dict(a['ended'],epoch=a['ended']['epoch']+.002)),'different end')
    rejects['wrong_end_order']=refusal(lambda:C['end_time'](dict(a['ended'],epoch=a['ended']['epoch']-.000001)),'disagree')
    rejects['offset_gt_10ms']=refusal(lambda:C['end_time'](dict(a['ended'],epoch=a['ended']['epoch']+.010001)),'disagree')
    return dict(v7_failed_start_10s_accepted=True,v7_effective_gap_us=old['gaps'][0]['cooldown_us'],
                v8_180s_accepted_and_counted=ok['spent'],v8_20_counted=evaluate(many[:20])['spent'],
                rejects=rejects,unclosed_tail_reported_starts=reported,final_idle_observed=False)

def fields(folder):
    path=folder/'data/capture232.jsonl'
    data=f.entries(path)
    before=data[0]
    app=f.get(folder/'data/nora219.json')
    rows=[dict(a,**b) for a,b in zip(src.csv_rows((folder/'data/flight.csv').read_bytes()),
                                   src.csv_rows((folder/'data/nora.csv').read_bytes()))]
    tiles=[x for x in (folder/'launch.log').read_text().splitlines() if x.startswith('S07Tiles')]
    def old(binding):
        N['binding232'](binding,dict(arm='F',period=1),app,150,211,rows[210],tiles[0],{})
    old(before['binding'])
    open_slots=[]
    def shift(binding,k,step):
        for view in ('main','mirror'):
            bits=binding[view]['globals']
            bits[k]=u.bit(N['floats232'](bits,192)[k]+step)
    for k in range(192):
        binding=deepcopy(before['binding'])
        shift(binding,k,.5)
        try:old(binding)
        except ValueError:continue
        open_slots.append(k)
    need(open_slots==list(u.SLOTS),'Wrong v7 open-slot set')
    partial={}
    series={}
    def check(items):
        prior=None
        for x in items:
            idx=x['index']
            prior=u.step(prior,idx,u.check_words(N,idx,x['binding'],rows[idx+60]))
    check(data)
    for pos,entry in enumerate(data):
        i=entry['index']
        misses=[]
        for k in open_slots:
            entry_copy=deepcopy(entry)
            shift(entry_copy['binding'],k,.5)
            try:u.check_words(N,i,entry_copy['binding'],rows[i+60])
            except ValueError:pass
            else:misses.append(k)
            probe=list(data)
            probe[pos]=entry_copy
            try:check(probe)
            except ValueError as e:series[f'{i}/{k}']=str(e)
            else:raise ValueError(f'Uncaught one-position change {i}/{k}')
        partial[i]=misses
    need(len(series)==335 and all(misses==[140] for misses in partial.values()),'Wrong slot controls')
    # Document a real limit. If a trusted source were rewritten as well, a
    # constant bias in N1 could pass the physical and trend screens together.
    changed=deepcopy(data)
    for x in changed:shift(x['binding'],140,.5)
    check(changed)
    zeros=deepcopy(data)
    for x in zeros:
        for view in ('main','mirror'):
            for k in open_slots:x['binding'][view]['globals'][k]=0
    zero_failure=refusal(lambda:check(zeros),'Wrong static')
    return dict(v7_open_at_150=open_slots,v8_single_position_screen_misses=partial,
                one_position_perturbations_rejected=len(series),errors=series,
                zero_fixture_rejection=zero_failure,remaining_intrinsic_limit='uniform +0.5 to all five main and mirror N1 values survives the physical screen alone',
                integrated_simulation_verified=False)

def record_guards(folder):
    record=f.get(folder/'record.json')
    inputs=record.pop('hashes')
    def check(trial):c.exact_record(trial,record,inputs)
    base=dict(record,hashes=inputs)
    check(base)
    cases={
        'two_forged_approvals':dict(base,forged_approval=True,timing_override='GRANTED'),
        'missing_key':{k:v for k,v in base.items() if k!='exclude'},
        'empty':{},'null':None,'list':[],'empty_hashes':dict(base,hashes={}),
        'false_to_zero':dict(base,grant_timing=0),'one_to_true':dict(base,period=True),
        'int_to_float':dict(base,rows=float(base['rows'])),
        'typed_nested':dict(base,heat=[True]),'changed_exclude':dict(base,exclude=['bad']),
    }
    cases['nested_override']=deepcopy(base)
    cases['nested_override']['chronology']['controller']['install_ok']=True
    cases['nested_hash_override']=deepcopy(base)
    cases['nested_hash_override']['hashes']['extra_file']='f'*64
    out={k:refusal(lambda:check(trial),'') for k,trial in cases.items()}
    out['duplicate_keys']=refusal(lambda:N['strict232']('{"grant_timing":false,"grant_timing":false}'),'Duplicate')
    out['duplicate_nested_keys']=refusal(lambda:N['strict232']('{"c":{"ok":true,"ok":false}}'),'Duplicate')
    return out

def source_guards(parent,folder,ledger):
    path=parent/'tampered-validator/duo-nora.py'
    f.need_local(path)
    path.parent.mkdir()
    path.write_text("raise AssertionError('untrusted validator executed')\n")
    reject={'changed_validator_with_matching_caller_sha':refusal(
        lambda:c.pinned(path,src.sha(path.read_bytes()),'FN'),'unapproved')}
    reject['other_arm']=refusal(lambda:c.pinned(src.S/'duo-nora.py',src.V7_APP,'FC'),'unapproved')
    def options(**opts):return dict(f.options(ledger),**opts)
    reject['missing_bundle_pin']=refusal(lambda:c.check(folder,**options(approved_bundle_sha256=None)),'Unpinned')
    reject['mislabel_fixture']=refusal(lambda:c.check(folder,**options(expected_pin='1'*64)),'Synthetic identity')
    bad=dict(f.BUNDLE,forged_approval=True)
    reject['changed_test_bundle_rehashed']=refusal(lambda:c.check(folder,**options(bundle=bad,
        approved_bundle_sha256=c.package232(bad,'FN'))),'Synthetic identity')
    pinned=json.loads(src.read(src.O/'snapshots/b230/spec.json',src.SPEC))
    for arm,table in [('A',c.FROZEN_A),('F',c.FROZEN_F)]:
        need({k:v[arm] for k,v in pinned['libs'].items()}==table,'Detached original lab library '+arm)
    fake=deepcopy(f.BUNDLE)
    del fake['synthetic']
    for k,pins in fake['libs'].items():pins['A']=c.FROZEN_A[k]
    reject['relabelled_test_library']=refusal(lambda:c.package232(fake,'FN'),'synthetic candidate')
    changed=deepcopy(fake)
    changed['libs']['hardware']['A']='b'*64
    reject['changed_A']=refusal(lambda:c.package232(changed,'FN'),'Changed A')
    changed=deepcopy(fake)
    changed['libs']['hardware']['F']='b'*64
    reject['changed_F']=refusal(lambda:c.package232(changed,'FN'),'Unapproved library')
    reject['missing_ledger']=refusal(lambda:c.check(folder,**options(debits=None)),'Independent')
    reject['missing_ledger_pin']=refusal(lambda:c.check(folder,**options(ledger_sha256=None)),'Unpinned')
    reject['reordered_ledger']=refusal(lambda:c.check(folder,**options(debits=list(reversed(ledger)))),'Unpinned')
    old=c.CLOCK['seal'](ledger)
    reject['postseal_manifest_drift']=refusal(lambda:C['audit_ledger'](
        [dict(ledger[0],snapshot_sha256='a'*64),*ledger[1:]],old),'changed')
    return reject

def packet_rejections(parent,folders,ledger):
    F,FN,T=folders
    old=runpy.run_path(str(src.V7/'collect232.py'))
    results={}
    def old_accept(folder,receipt=False):
        v=old['extra' if receipt else 'check'](folder,**f.BASE_OPTIONS)
        need(v['assessment']=='indeterminate' and v['grant_timing'] is False,'Unexpected legacy grant')
    # CE1. The old top-level subset test accepted both approvals.
    forged=clone(T,parent,'legacy-ce1')
    receipt=old['check'](forged,**f.BASE_OPTIONS)
    fake=dict(forged_approval=True,timing_override='GRANTED')
    f.write(forged/'record.json',dict(receipt,hashes=old['hashes'](forged),**fake))
    old_accept(forged,True)
    fake_v8=clone(F,parent,'ce1',True)
    f.write(fake_v8/'record.json',dict(f.get(fake_v8/'record.json'),**fake))
    results['ce1_extra']=refusal(lambda:c.extra(fake_v8,**f.options(ledger)),'Unexpected receipt keys')
    results['ce1_compare']=refusal(lambda:compare.compare([fake_v8,FN],**f.options(ledger)),'Unexpected receipt keys')
    # CE2. Reseal even the synthetic outer snapshot here to isolate the
    # independent Uniforms check, without affecting the original ledger.
    broken=clone(F,parent,'ce2')
    path=broken/'data/capture232.jsonl'
    entries=f.entries(path)
    for row in entries:
        for view in ('main','mirror'):
            for k in (*range(104,108),*range(164,168),*range(184,188)):
                row['binding'][view]['globals'][k]=u.bit(99.)
    f.write_entries(path,entries)
    f.reseal(broken)
    old_accept(broken)
    updated=[f.debit(broken,1)]
    f.write(broken.parent/'mutated-synthetic-ledger.json',updated)
    results['ce2_bad_uniforms']=refusal(lambda:c.check(broken,**f.options(updated)),'Wrong static Uniforms')
    # CE4. The nora mode has no device SHA in the v7 transcript.
    timing=clone(T,parent,'ce4')
    path=timing/'data/nora219.json'
    app=f.get(path)
    app['startup_ms']+=1
    f.write(path,app)
    old_accept(timing)
    results['ce4_changed_timing_startup']=refusal(lambda:c.check(timing,**f.options(ledger)),'external export')
    # CE5. An extreme warm-up skip remains visible in the exception.
    warm=clone(F,parent,'ce5')
    path=warm/'data/flight.csv'
    rows=src.csv_rows(path.read_bytes())
    rows[29]['skips']='99'
    f.table(path,rows)
    f.reseal(warm)
    old_accept(warm)
    updated=[f.debit(warm,1)]
    f.write(warm.parent/'mutated-synthetic-ledger.json',updated)
    try:c.check(warm,**f.options(updated))
    except c.Excluded232 as excluded:
        result=excluded.result
        need('abnormal warm-up retries or missing displays' in result['exclude'] and
             result['chronology']['drawables']['lead']['skips']==101 and
             result['grant_timing'] is False,'Missing warm-up exclusion evidence')
        results['ce5_warmup']=[result['exclude'],result['skipped_drawables']]
    else:raise ValueError('Missed pre-roll anomaly')
    # E2. Swap two files together with their per-frame CRCs and both inner
    # manifests. The externally sealed transcript must not be replaced.
    swapped=clone(F,parent,'swap')
    path=swapped/'data/capture232.jsonl'
    entries=f.entries(path)
    a,b=entries[:2]
    p,q=(swapped/'data'/x['files'][0] for x in (a,b))
    left,right=p.read_bytes(),q.read_bytes()
    p.write_bytes(right)
    q.write_bytes(left)
    a['rgba_crc32'],b['rgba_crc32']=b['rgba_crc32'],a['rgba_crc32']
    f.write_entries(path,entries)
    f.reseal(swapped)
    old_accept(swapped)
    results['e2_swap_and_joint_reseal']=refusal(lambda:c.check(swapped,**f.options(ledger)),'external export')
    # Establish the limitation when the external root of trust is also
    # controlled by the party changing the data. This is never an approval.
    rewritten=[f.debit(swapped,1)]
    result=c.check(swapped,**f.options(rewritten))
    need(not result['identity_verified'] and not result['source_authenticated']
         and not result['grant_timing'] and result['assessment']=='indeterminate','False source grant')
    f.write(swapped.parent/'also-rewritten-untrusted-ledger.json',rewritten)
    # Zero-PNG path checks. Legitimate no-capture was already inspected.
    for name,file,key,reason in [('spec','spec.json','timing_override','Unexpected controller'),
          ('before','before.json','forged_approval','Unexpected controller'),
          ('after','after.json','install_permitted','Unexpected controller'),
          ('ended','ended.json','grant_timing','Unexpected controller')]:
        trial=clone(T,parent,'keys-'+name)
        path=trial/file
        f.write(path,dict(f.get(path),**{key:True}))
        results['extra_'+name]=refusal(lambda:c.check(trial,**f.options([f.debit(trial,1)])),reason)
    for name,modifier in [('extra_lab_key',lambda app:app['lab'].update(approval=True)),
                          ('bool_id',lambda app:app['lab']['libs']['hardware'].update(id=True))]:
        trial=clone(T,parent,name)
        path=trial/'data/nora219.json'
        app=f.get(path)
        modifier(app)
        f.write(path,app)
        results[name]=refusal(lambda:c.check(trial,**f.options([f.debit(trial,1)])),'Unexpected app')
    return dict(v7_reproduced=['CE1','CE2','CE4','CE5','E2 joint rewrite'],v8_rejected=results,
                remaining_limit='Replacing both the packet and its trusted external snapshot can still fool an offline structural check',
                source_authenticated=False,grant_timing=False)
