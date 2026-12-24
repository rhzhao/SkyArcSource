"""Exercise only CPU functions and in-memory substitutes, no app, GPU or clocks."""
from pathlib import Path
from copy import deepcopy
import os, subprocess, runpy, tempfile
import slope
from cpu_export import host_command, read_case
from selfcheck import HERE, BIN, check, rejected

def run(tmp):
    root=HERE/'lean/full/graphics/src/apple/meter'
    (tmp/'report_body.rs').write_text((root/'report.rs').read_text().replace('//!','//',1))
    source=(HERE/'cpu_export.rs').read_text()
    synthetic=source[source.index('fn fixture('):source.index('#[test]\nfn four_exports_no_replacement')]
    synthetic=synthetic.replace('recovery: if guard { None } else { Some(vec![]) },','recovery: None,')
    (tmp/'synthetic.rs').write_text(synthetic.replace('dvfs_guard: guard,','dvfs_guard: guard,lean_host:false,'))
    source=(root/'worker.rs').read_text()
    parts=[source[source.index('#[derive(Default)]\nstruct Life'):source.index('    fn submit(')]+'}\n',
           source[source.index('#[derive(Default)]\nstruct Ledger'):source.index('fn command(')],
           "impl Gpu<'_> {\n"+source[source.index('    fn prepare('):source.index('fn execute(')]]
    (tmp/'lean_body.rs').write_text(''.join(parts))
    env=dict(os.environ,HOME=str(tmp),TMPDIR=str(tmp),I1_MODULE=str(tmp),CARGO_PKG_VERSION='CPU-FIXTURE',
             CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
    out=tmp/'lean-cpu'
    subprocess.run(host_command(tmp,HERE/'lean_cpu.rs',out)+['-C','opt-level=1'],env=env,check=True)
    subprocess.run([out,'--test-threads','1'],env=env,check=True)
    folder=tmp/'Documents/SkyTrials/CPU-FIXTURE-lean'
    validate=runpy.run_path(str(HERE.parent/'I2/duo-meter-export.py'))['validate']
    for suffix in ('stop','bad'):
        bad=folder.parent/(folder.name+'-'+suffix)
        rejected_run=validate(bad)
        check(not rejected_run['expected'] and not rejected_run['recovery_eligible']
              and rejected_run['valid']==0 and not slope.load(bad)['deferred_verified'],
              'invalid deferred output passed')
    print('I2 and slope: cancellation and last-lane repeated error are evidence only, valid=0')
    result=validate(folder)
    check(result['expected'] and result['lean_host'] and not result['recovery_eligible'],'bad lean summary')
    diag=slope.load(folder)
    check(diag['lean_host'] and diag['deferred_verified'],'missing deferred receipt')
    c,d=read_case(folder)
    for key,value in [('deferred_verified',False),('recovery_requested',True),('dvfs_guard',True)]:
        rejected(slope.analyse,dict(c,**{key:value}),d,{})
    for key,value in [('input_words_checked',1),('sealed_at',1),('alu_words_checked',1),
                      ('alu_outputs',4),('texture_words',[]),('errors',1),('max_abs',1.0)]:
        bad=deepcopy(c)
        bad['fixture_audit'][key]=value
        rejected(slope.analyse,bad,d,{})
    print('Isolated audit rejects 10 incomplete, altered, or cross-mode records')
    print('I2 synthetic isolated lean quick accepted, recovery=false, no hardware work')
    print('CPU-only stand-in root',tmp)
if __name__=='__main__':
    run(Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='CPU-FIXTURE-lean-')))
