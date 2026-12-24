"""Run only the platform-independent serializer against labelled, synthetic inputs."""
from pathlib import Path
from copy import deepcopy
import os
import json
import slope
import patch
import runpy
import subprocess
import tempfile
from selfcheck import HERE,RUST,BIN,check,rejected


def read_case(root):
    return [json.loads((root/name).read_text()) for name in ('checks.json','device.json')]


def newer_fixture(root, validate):
    # Synthetic lab metadata to exercise the >=221 generation gate even when
    # C03 has loaded only a prefix of the A libraries at cancellation.
    nora=runpy.run_path(str(HERE.parent/'I2/duo-nora.py'))
    c,d=read_case(root)
    dest=root.parent/'CPU-ONLY-223'/root.name
    dest.mkdir(parents=True)
    (dest/'meter.csv').write_bytes((root/'meter.csv').read_bytes())
    c['build']=d['build']='223'
    lab=d['app_libraries']
    empty=not lab['content']
    lab['libs']={key:dict(id=i,loaded=not empty or i==0,
                          origin='-' if empty and i else 'A',
                          sha256='' if empty and i else nora['BASE'][i],note='')
                 for i,key in enumerate(nora['LIBS'])}
    observed={k:v for k,v in lab.items() if not empty or k not in ('content','seal_version')}
    c['seal_before']=c['seal_after']=lab['seal']=nora['generation'](observed)
    c['recovery_seal']['seal']=[lab['seal']]*2
    (dest/'device.json').write_text(json.dumps(d))
    (dest/'checks.json').write_text(json.dumps(c))
    result=validate(dest,c['run'],223,c['mode'])
    check(not result['expected'] and not result['recovery_eligible'],'certified synthetic zero-command run')
    for field in ['content_bound','metadata_stable','recovery_safe']:
        (dest/'checks.json').write_text(json.dumps(dict(c,**{field:True})))
        rejected(validate,dest)
    (dest/'checks.json').write_text(json.dumps(c))
    stale=deepcopy(d)
    stale['app_libraries']['resources']+='-altered'
    (dest/'device.json').write_text(json.dumps(stale))
    rejected(validate,dest)
    (dest/'device.json').write_text(json.dumps(d))


def replay_cases(folder,validate,handoff):
    for name in ('coldcancel','coldfail','readycancel','RT','lostledger'):
        root=folder/('CPU-FIXTURE-'+name)
        result=validate(root)
        checks,device=read_case(root)
        summary=slope.load(root)
        check(not result['expected'] and not result['recovery_eligible']
              and summary['pre_submit']==(name!='lostledger')
              and not checks['content_bound'] and not checks['metadata_stable'],'wrong zero-submit verdict')
        for field in ('recovery_safe','content_bound','metadata_stable'):
            rejected(slope.analyse,dict(checks,**{field:True}),device,{})
        newer_fixture(root,validate)
        print("I2 synthetic 220/223 zero-command evidence only, stale seal and 3 false proofs rejected",name)
    for name in ('guard','returned'):
        label='CPU-FIXTURE-'+name
        root=folder/label
        result=validate(root,label,220,'quick')
        check(result['expected'],'rejected synthetic '+name)
        checks, device=read_case(root)
        summary=slope.load(root)
        extra=slope.load(root,drift_v4=True)
        check(extra.pop('drift_diag')['command_source']=='recorded','wrong modern command ids')
        for b in extra['blocks']:
            v4=b.pop('drift_diag')
            if b['thermal'] or b['run_thermal_drift'] or not b['writes_drift']:
                check(not v4['drift_signature_v4'] and not v4['regime_coherence'],'invented v4 label')
        check(summary==extra,'altered v3 diagnostics')
        if name=='guard':
            check(summary['dvfs_guard'] and summary['settle_count']==2
                  and not summary['unsettled_blocks'] and not summary['observed_drift'],'bad guard')
            # A regular, non-recovering process does not request C03 content hashing.
            unbound, ordinary=deepcopy(checks), deepcopy(device)
            unbound['content_bound']=False
            unbound['recovery_seal']['content']=ordinary['app_libraries']['content']=''
            slope.analyse(unbound,ordinary,{})
            unbound['recovery_requested']=True
            rejected(slope.analyse,unbound,ordinary,{})
            for obj,field,value in [('probe','valid',True),('probe','command',2),
                                    ('probe','gpu_gap_ms',0),('probe','thermal0',1),
                                    ('row','post_warmup_cpu_ms',0.5),('row','pstate_unsettled',True),
                                    ('top','dvfs_guard',False),('top','recovery_requested',True),
                                    ('top','missing_callback',{'status':4})]:
                bad=deepcopy(checks)
                target={'probe':bad['settle_samples'][0],'row':bad['tests'][4],'top':bad}[obj]
                target[field]=value
                rejected(slope.analyse,bad,device,{})
            slow=dict(checks['tests'][4],post_warmup_cpu_ms=0.1,pstate_unsettled=True)
            # Deliberately unstable 4-command sequence, triggered by the prior GPU gap.
            probes=[dict(checks['settle_samples'][0],ordinal=i,gpu_ms=x) for i,x in enumerate((.2,.1,.2,.1))]
            group=[dict(role='warmup',_gap=6.0)]+probes
            slope.validate_guard(slow,group,True,True)
            rejected(slope.validate_guard,slow,group[:-1],True,True)
            rejected(slope.validate_guard,slow,group+[probes[0]],True,True)
            print('Guard probes separate, CPU and GPU triggers, 4-command cap, 12 invalid edits rejected')
        else:
            check(summary['observed_reasons']==['thermal:run:alu:262144']
                  and summary['observed_drift'] and summary['contrasts'][-1]['drift_endpoint']
                  and device['thermal0']==device['thermal1']==0,'lost hot block')
            for field,value in [('drift',False),('drift_reasons',[]),('content_bound',False)]:
                rejected(slope.analyse,dict(checks,**{field:value}),device,{})
            stale=deepcopy(device['app_libraries'])
            stale['content']='baaabbccdd113344'
            link=dict(checks,live=0,app_libraries=stale)
            rejected(handoff,dict(arm='A',mode='nora'),
                     dict(meter_handoff=link,run=label+'-nora',build=device['build'],lab=device['app_libraries']))
            old=deepcopy(checks)
            for key in ('drift_version','settle_samples','dvfs_guard','gap_version'):
                del old[key]
            for sample in old['samples']:
                del sample['command']
            old.update(drift=False,drift_reasons=[])
            replay=slope.analyse(old,device,{})
            check(replay['observed_drift'] and replay['legacy_thermal_omission']
                  and not replay['drift'],'legacy drift omission not reported')
            print('0 -> 1 -> 0 full-block excursion, legacy omission, stale content and flag rejection OK')
    checks,device=read_case(folder/'CPU-FIXTURE-quick')
    for key in ('bracket_max_gap_ms','pre_warmup_gap_ms'):
        bad=deepcopy(checks)
        bad['tests'][4][key]=40
        rejected(slope.analyse,bad,device,{})
    rejected(slope.analyse,dict(checks,receipt_grace_commands=[1]),device,{})
    checks['samples'][0]['thermal1']=1
    rejected(slope.analyse,checks,device,{})
    checks.update(drift=True,drift_reasons=['thermal:reference_warmup'])
    check(slope.analyse(checks,device,{})['observed_drift'],'lost reference drift')
    print('Reference-only excursion, changed flag and matching reason OK')


def host_command(tmp, source, target):
    # Use existing, pinned host serde artifacts. Do not build dependencies or the client.
    cache=RUST/'target/native-4d6b912c4c5cc2465d70/release/build'
    cmd=[BIN/'rustc','--edition','2021','--test',source,'-o',target]
    for name in ['serde','serde_core','serde_json','serde_derive','itoa','memchr','zmij']:
        for output in (cache/name).glob('*/out'):
            cmd+=['-L','dependency='+str(output)]
            if name in ('serde','serde_json'):
                items=list(output.glob('lib'+name+'-*.rlib'))
                if len(items)==1:
                    cmd+=['--extern',name+'='+str(items[0])]
    return cmd


def prepare(tmp,source=HERE):
    body=(source/'meter/report.rs').read_text()
    (tmp/'report_body.rs').write_text(body.replace('//!','//',1))
    menu=(source/'meter.rs').read_text()
    body=menu[menu.index("use super::{trial"):].replace("use block2::RcBlock;","").replace("use objc::{msg_send, runtime::Object, sel, sel_impl};","")
    body=body[:body.index("    pub(super) fn attach(")]+"}\n"+body[body.index("impl Drop for Notice"):]
    body=body.replace('include!("meter/sha.in")', "crate::SHAS")
    (tmp/'menu_body.rs').write_text(body)
    # Compile the actual presentation branch with a CPU stand-in for addPresentedHandler.
    branch=patch.EDITS['render.rs'][-1][1]
    hook=branch[branch.index("if let Some(notice)"):branch.index("cmd.present_drawable")]
    (tmp/'notice_hook.rs').write_text("{"+hook+"}")
    worker=(HERE/'meter/worker.rs').read_text()
    (tmp/'ledger_body.rs').write_text(worker[worker.index("#[derive(Default)]\nstruct Ledger"):worker.index("fn command(")])
    (tmp/'gate_body.rs').write_text(worker[worker.index("#[derive(Default)]\nstruct Life"):worker.index("    fn submit(")]+"}\n")
    platform=(HERE/'meter/platform.rs').read_text()
    (tmp/'retire_body.rs').write_text(platform[platform.index("pub(super) fn retire"):])
    button=patch.EDITS['ui.rs'][2][1]
    (tmp/'home_button.rs').write_text("{"+button[button.index("c.button("):button.index("// Top-right status.")]+"}")
    env=dict(os.environ,HOME=str(tmp),TMPDIR=str(tmp),I1_MODULE=str(tmp),CARGO_PKG_VERSION='CPU-FIXTURE',
             CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
    return env


def run(tmp):
    env=prepare(tmp)
    cmd=host_command(tmp,HERE/'cpu_export.rs',tmp/'cpu-export')
    subprocess.run(cmd,env=env,check=True)
    result=subprocess.run([tmp/'cpu-export','--test-threads','1','--show-output'],env=env,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    print(result.stdout, end='')
    result.check_returncode()
    warnings=[s for s in result.stdout.splitlines() if 'Duo meter menu unconfirmed' in s]
    check(warnings==['Duo meter menu unconfirmed attempts=3 worker=false']*4,
          'each exhausted notice must emit exactly once')
    for case in ('zero_menu_stops_once_without_a_workload','mixed_unsubmitted_and_zero_share_one_budget',
                 'natural_retries_pressure_and_simultaneous_duplicates',
                 'pressure_after_drawable_loss_cannot_renew_the_budget'):
        block=result.stdout.split('---- meter::'+case+' stdout ----')[1].split('----')[0]
        check(block.count('Duo meter menu unconfirmed')==1 and 'Duo meter menu ready' not in block,
              'wrong notice outcome '+case)
    print('Four exhausted pages, exactly one unconfirmed per page, no further redraw for 360 ticks')
    validate=runpy.run_path(str(HERE.parent/'I2/duo-meter-export.py'))['validate']
    handoff=runpy.run_path(str(HERE.parent/'I2/duo-nora.py'))['check_handoff']
    replay_cases(tmp/'Documents/SkyTrials',validate,handoff)
    for mode in ('quick','full','cancel','fail'):
        label='CPU-FIXTURE-'+mode
        result=validate(tmp/'Documents/SkyTrials'/label,label,220,mode)
        if not result['expected']:
            raise ValueError('I2 rejected '+label)
        root=tmp/'Documents/SkyTrials'/label
        device=json.loads((root/'device.json').read_text())
        checks=json.loads((root/'checks.json').read_text())
        link=dict(checks,live=checks['resources']['live'],app_libraries=device['app_libraries'])
        app=dict(meter_handoff=link,run=label+'-nora',build=device['build'],lab=device['app_libraries'])
        meta=dict(arm='A',mode='nora')
        handoff(meta,app)
        link['seal_after']='stale'
        try:
            handoff(meta,app)
        except ValueError:
            pass
        else:
            raise ValueError("stale handoff accepted")
        diagnosis=slope.load(root)
        diag4=slope.load(root,drift_v4=True)
        if mode in ('cancel','fail'):
            check(diag4.pop('drift_diag')['reason']=='outcome_only' and diagnosis==diag4,
                  'v4 certified a negative control')
        if len(diagnosis['slopes']) != (8 if mode=='full' else 0):
            raise ValueError("missing memory slope")
        if diagnosis['observed_drift'] or diagnosis['incomplete'] != (mode in ('cancel','fail')):
            raise ValueError("wrong synthetic drift")
        if mode=='full':
            checks['samples'].pop()
            try:
                slope.analyse(checks,device,{})
            except ValueError:
                pass
            else:
                raise ValueError("incomplete passing bracket accepted")
        print('I2.validate + handoff + stale rejection + slope OK',label,result['status'],'synthetic only')
if __name__=='__main__':
    out=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='CPU-FIXTURE-'))
    print('CPU-only synthetic export root',out)
    run(out)
