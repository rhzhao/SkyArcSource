"""Offline integration using I2's explicitly synthetic fixture. No GPU or capture."""
import json, subprocess, os
import runpy
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch as replace

import static_check
from test_proof import Audit
import verify


def write_rows(file,header,rows):
    with file.open('x') as stream:
        print(header,file=stream)
        for row in rows:
            print(*row,sep=',',file=stream)


def check(vb,merge=False):
    i2=static_check.OPS7/'I2'
    with replace.dict(sys.modules,dict(patch=static_check.module(i2))):
        fixture=runpy.run_path(str(i2/'selftest.py'))
    meta,app,tables=fixture['fixture'](mode='nora-stages',period=1,q=1,arm='VO')
    real=runpy.run_path(str(verify.i2_path()))
    meta['build']=221
    app.update(build='221',interrupted=False,end_thermal=1,end_battery_state=2,end_low_power=0)
    lab=app['lab']
    lab.update(partial='',seal_version=2,content='1'*16,build_scope='legacy',build_manifest='e'*64)
    lab['seal']=real['generation'](lab)
    for r,t in zip(tables['flight.csv'],tables['nora.csv']):
        t.update(displayed=str(int(float(r['present_s'])>0)),in_flight='3')
    src=Audit()
    src.setUp()
    src.empty_tail(652)
    for row,stats in zip(tables['route218.csv'],src.route):
        row.update(stats)
    root=Path(tempfile.mkdtemp(dir=static_check.OUT,prefix='synthetic-i2-'))
    data=root/'data'
    data.mkdir()
    for row in tables['route218.csv']:
        row.update({k:row.pop(k) for k in ('requested','actual','library_sha256','resources','library_origin')})
    for name,blob in fixture['virtual'](meta,app,tables).items():
        ((root if name=='run.json' else data)/name).write_bytes(blob)
    write_rows(data/'v3.frames.csv',verify.FRAMES,src.frames)
    write_rows(data/'v1.frames.csv',verify.V1,src.v1)
    write_rows(data/'v3.pages.csv',verify.PAGES,src.pages)
    write_rows(data/'v3.rows.csv',verify.ROWS,src.rows)
    write_rows(data/'v3.groups.csv',verify.GROUPS,src.groups)
    write_rows(data/'v3.controls.csv',verify.CONTROLS,src.controls(vb,merge))
    if merge:
        rows=[[i,0,1,2,0]+([0,1,2,6,101,0,3,0] if i<=651 else [0]*8) for i in range(1,691)]
        for k in range(276,246,-1):
            rows[k:k]=[[k,0,1,2,1,1,2,2,6,101,3,6,5],[k,0,1,2,2,2,3,2,6,101,6,12,8]]
        write_rows(data/'v3.merge.csv',verify.MERGE,rows)
    if vb: write_rows(data/'v3.vb.csv',verify.VB,src.vb)
    (data/'v3.seal').write_text(f'{"VB" if vb else "VM" if merge else "VO"},690,{meta["run"]}\n')
    import test_binding
    if not merge and not vb:test_binding.build()
    test_binding.check(data,meta['run'],lab['seal'],vb,merge)
    from test_record import bound_trace
    (root/'launch.log').write_bytes(bound_trace(data,run=meta['run'],seal=lab['seal']))
    receipt={str(p.relative_to(root)):verify.digest(p) for p in root.rglob('*') if p.is_file()}
    (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
    result=verify.verify(root,vb,c03=5,merge=merge)
    assert len(result['independent_empty_frames'])==39
    assert result['terminal_schema']==2 and result['c03_revision']==5
    assert result['component_lengths_and_crc_checked'] and not result['exit_proven_by_archived_log']
    assert not any(result[k] for k in ('v_allowed','deadline_proven_by_archived_log','image_equivalence_proven','artifact_binding_proven'))
    print('synthetic only', 'VB' if vb else 'VM' if merge else 'VA', result['frames'],'frames, 39 legitimate empty frames')
    if merge or vb:
        try: verify.verify(root,c03=5)
        except ValueError as e: assert 'extraneous' in str(e) or 'Invalid ledger artifact' in str(e), e
        else: raise AssertionError('secondary proof mislabeled VA')
    if not vb and not merge:
        from test_record import check as record_test
        record_test(data,lab['seal'])
        test_close(data,root,fixture,meta,app,tables,real)
        for kw in ({},{'c03':None},{'c03':5.0},{'c03':True},{'c03':6}):
            try: verify.verify(root,**kw)
            except (TypeError,ValueError):pass
            else: raise AssertionError('missing or mismatched version')
        def rejected(reason):
            try:verify.verify(root,c03=5)
            except (RuntimeError,ValueError) as e:assert reason in str(e),str(e)
            else:raise AssertionError(reason)
        console=root/'launch.log'
        final=console.read_text()
        def log(text):
            console.write_text(text)
            receipt['launch.log']=verify.digest(console)
            (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
        log(bound_trace(data,run=meta['run'],seal=lab['seal'],empty=True).decode())
        rejected('incomplete final ledger')
        log(final)
        with replace.dict(receipt):
            receipt['data/v3.vb.csv']='a'*64
            log(final)
            rejected('receipt and collected files disagree')
        for file in [k for k in receipt if k.startswith('data/')]:
            with replace.dict(receipt):
                del receipt[file]
                log(final)
                rejected('receipt and collected files disagree')
        print('Exact data set: stale variant hash and each individually missing data hash rejected')
        log(final.replace('"late": []','"unexpected": [], "late": []'))
        assert verify.verify(root,c03=6)['c03_revision']==6
        rejected('Wrong terminal revision')
        log(final.replace('"late": []','"unexpected": ["X"], "late": []'))
        rejected('Wrong public close fields')
        log(final.split('V219')[0])
        rejected('missing successful V219 closure')
        log(final.replace('valid=true','valid=false'))
        rejected('out-of-order receipt')
        log(final.split('Duo219 closed')[0])
        rejected('Duo219 public close')
        log(final.replace(lab['seal'],'b'*16))
        rejected('seal drift')
        log(final+'Duo219 stale close_part name=V3 ok=true after close\n')
        rejected('error precedes collection')
        log(final[:-1])
        rejected('missing successful V219 closure')
        log(final)
        (data/'v3.seal.part').write_text('unfinished')
        rejected('partial or linked')
        (data/'v3.seal.part').unlink()
        (data/'extra').symlink_to('absent')
        rejected('partial or linked')
        (data/'extra').unlink()
        (root/'complete.json').unlink()
        rejected('missing, linked or oversized')
        log(final)
        verify.verify(root,c03=5)
        print('Collector rejects early, false, torn, partial, linked and absent records')
    marker=data/'v3.invalid'
    marker.write_text('fixture interruption')
    try: verify.verify(root,vb,c03=5,merge=merge,i2=verify.i2_path().parent)
    except ValueError as e: assert 'invalidated' in str(e)
    else: raise AssertionError('interrupted run accepted')
    marker.rename(root/'fixture-abort-marker')
    with (data/'v3.rows.csv').open('a') as stream:
        print('extra',file=stream)
    try: verify.verify(root,vb,c03=5,merge=merge)
    except ValueError as e:
        assert 'receipt mismatch' in str(e), e
        print('Rejected appended row as expected')
    else: raise AssertionError('mixed export accepted')


def test_close(data,root,fixture,meta,app,tables,real):
    from test_lifecycle import source
    code=source(False,False).split('fn main(){')[0].rstrip()[:-1]
    main="""pub(super) fn exercise(){
        let mut probe=Probe::open(&DeviceRef).unwrap();
        let scenario=std::env::args().nth(1).unwrap();
        std::fs::copy("saved.csv","v3.frames.csv").unwrap();
        probe.serial=if scenario=="early"{689}else{690};
        if scenario=="pending" {probe.pending=Some(Ok(()));}
        if scenario!="no_positive" {probe.evidence.note(247,false,2);}
        if scenario!="no_candidate" {probe.evidence.note(247,true,0);}
        if scenario=="callback-0-0" || scenario=="callback--1-0" {
            let meta=serde_json::from_slice(&std::fs::read("nora219.json").unwrap()).unwrap();
            let why=close::join(&probe.dir,&meta).unwrap_err();
            assert_eq!(why,if scenario=="callback-0-0" {"missing presentation callback 1"}
                        else {"missing final presentation callback 690"});
        }
        let result=probe.publish(scenario!="v1failed");
        if let Err(why)=result {probe.fail(&why);}
    }
}
fn main(){
 let args:Vec<_>=std::env::args().collect();
 assert!(v3::init(&args,true));
 let source=std::path::Path::new(&args[2]);
 for name in ["nora.csv","flight.csv","route218.csv","nora219.json","v1.frames.csv","saved.csv"] {
    let p=source.join(if name=="saved.csv"{"v3.frames.csv"}else{name});
    if p.exists(){std::fs::copy(p,name).unwrap();}
 }
 v3::exercise();
}
"""
    src=static_check.plan(False)['v3.rs']
    publish=src[src.index('    pub(super) fn publish('):src.index('    pub(super) fn fail(')]
    code=code.replace('    pub(super) fn fail(',publish+'    pub(super) fn fail(')
    code=code.replace('mod close {#[path="'+str(static_check.J/'V3/tail_io.rs')+'"] pub(super) mod tail;}','')
    code=code.replace('mod audit{pub type Evidence=bool;}',
           '#[path="'+str(static_check.J/'V3/v3_core.rs')+'"] mod audit; #[path="'+str(static_check.J/'V3/v3_close.rs')+'"] mod close;')
    # Retain the frozen R7 V1 verifier, including its own read/CRC and shape checks.
    v1=static_check.plan(False)['v219.rs']
    consts=''.join(x+'\n' for x in v1.splitlines() if x.startswith(('const FRAMES:', 'const HEADER:')))
    snapshot=v1[v1.index('use std::os::unix::fs::MetadataExt;'):v1.index('// Close even an empty trial')]
    snapshot+=v1[v1.index('fn valid_label('):v1.index('fn run_label(')]
    code=code.replace('mod v3 {','mod geometry {pub mod v219 {use std::io;'+consts+snapshot+'}}\nmod v3 {')
    code=code.replace('String::from("unit")','String::from("'+app['lab']['seal']+'")')
    (root/'test.rs').write_text(code+main)
    build=next((static_check.D/'target').glob('native-*/release/build'))
    cmd=['rustc','--edition','2021','test.rs','--extern','serde_json='+str(sorted((build/'serde_json').glob('*/out/lib*.rlib'))[-1])]
    cmd+=['--extern','flate2='+str(sorted((build/'flate2').glob('*/out/lib*.rlib'))[0])]
    for dep in build.glob('*/*/out'):cmd+=['-L','dependency='+str(dep)]
    subprocess.run(cmd,cwd=root,check=True)
    def run(case,success=False):
        home=root/case
        out=home/'Documents/SkyTrials/fixture'
        out.mkdir(parents=True)
        subprocess.run([root/'test',case,data,'--run','fixture','--duo','nora-stages','--experiment219','VO','--v3-proof'],
            cwd=out,env=dict(os.environ,HOME=str(home)),check=True,capture_output=True)
        assert (out/'v3.invalid').exists()!=success,case
        assert (out/'v3.seal').exists()==success,case
        if success: assert (out/'v3.seal').read_text()=='VO,690,fixture\n'
    run('complete',True)
    f=data/'nora219.json'
    old=f.read_bytes()
    for key in ('crc','requested','partial'):
        broken=json.loads(old)
        if key=='crc':broken['files_crc32']['flight.csv']='bad'
        else:broken['lab'][key]='A'
        f.write_text(json.dumps(broken))
        run(key)
    f.write_bytes(old)
    for case in ('pending','early','v1failed','no_candidate','no_positive'):run(case)
    for name in ('v1.frames.csv','v3.frames.csv'):
        f=data/name
        before=f.read_bytes()
        f.write_bytes(b''.join(before.splitlines(True)[:-1]))
        run('missing-'+name)
        f.write_bytes(before)
    def rewrite():
        for name,blob in fixture['virtual'](meta,app,tables).items():
            ((root if name=='run.json' else data)/name).write_bytes(blob)
        receipt={str(p.relative_to(root)):verify.digest(p) for p in [root/'run.json',root/'launch.log',*data.iterdir()]}
        (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
    for case,key,values in [('gpu','flight.csv',dict(status='5')),('sentinel','route218.csv',dict(candidates='4294967295')),
           ('serial','nora.csv',dict(serial='689')),('submit','nora.csv',dict(submit_s='0'))]:
        with replace.dict(tables[key][-1],values):
            rewrite()
            try:real['validate'](root)
            except ValueError as e:print('R7 I2 rejects',case,e)
            else:raise AssertionError(case)
            run(case)
    for at in (0,-1):
        for shown,seen in [('-1','0'),('0','1')]:
            with replace.dict(tables['flight.csv'][at],present_s=shown),replace.dict(tables['nora.csv'][at],present_seen=seen,displayed='0'):
                rewrite()
                real['validate'](root)
                run(f'callback-{at}-{seen}',seen=='1')
                if seen=='0':
                    try:verify.verify(root,c03=5)
                    except ValueError as e:assert ('final presentation callback 690' if at==-1 else 'presentation callback at [1]') in str(e),e
                    else:raise AssertionError('absent callback')
                else:verify.verify(root,c03=5)
    lab=app['lab']
    for i,value in enumerate(('missing',1,True,'2',2.0,None)):
        with replace.dict(lab):
            if value=='missing': del lab['seal_version']
            else: lab['seal_version']=value
            rewrite()
            try:verify.verify(root,c03=5)
            except ValueError as e: assert 'seal_version' in str(e), e
            else:raise AssertionError('bad seal_version')
            run('seal-version-'+str(i))
    print('Missing and mistyped seal_version rejected in Rust publisher and offline verifier')
    with replace.dict(app,interrupted=True):
        rewrite()
        try:real['validate'](root)
        except ValueError as e:print('R7 I2 rejects interrupted',e)
        else:raise AssertionError('interrupted')
        run('interrupted')
    rewrite()
    print('Independent V3 Rust join distinguishes callback 1 and final callback 690')
    print('Synthetic V1 + V3 closure rejects absent callbacks, bad CRC, requested, partial, pending and early end. Seen zero only as undisplayed.')


if __name__=='__main__':
    check(False)
    check(True)
    check(False,True)
