"""Pure CPU compatibility check: exact finalizer calls and C03 registry, synthetic results."""
import runpy
from types import SimpleNamespace
from pathlib import Path
import subprocess
import tempfile
import compose
from selfcheck import HERE, BIN, check

HOST = runpy.run_path(str(HERE.parent/'I2/ledger_guard.py'))
PREFIX = b'Duo start mode=nora-stages run=CpuR8 legs=1\nDuo done rows=690 interrupted=false\n'
SHIM = r'''
#![allow(dead_code, unused_mut)]
fn flag(s:&str)->bool {std::env::args().any(|a|a==s)}
mod geometry {pub mod v219 {pub fn finish()->bool{!crate::flag("fail1")}}}
mod v3 {
    pub fn launched()->bool{crate::flag("proof")}
    pub fn requested()->bool{launched()}
    pub fn abort(_: &str){}
}
mod lab218 {
    pub enum Arm {VS,VO}
    pub fn arm()->Arm{if crate::flag("VS"){Arm::VS}else{Arm::VO}}
    fn requested()->&'static str{if crate::flag("VS"){"VS"}else{"VO"}}
    fn actual()->String{requested().into()}
    fn seal()->String{"0123456789abcdef".into()}
    fn json_escape(s:&str)->String{s.into()}
    pub static V3_ARGS: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    /*REGISTRY*/
}
mod gpu {
    pub struct Fake {pub scene:Option<Scene>}
    pub struct Scene {pub v3_probe:Option<Probe>}
    impl Scene {fn v3_close(&mut self,_:&str){}}
    pub struct Probe;
    impl Probe {
        fn publish(&mut self,ok:bool)->Result<(),String>{
            if ok && !crate::flag("fail3"){Ok(())}else{Err("failed".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    impl Fake { /*JOINT*/ }
}
struct Client {gpu:gpu::Fake,trial:Option<()>}
impl Client {
    fn finish(&mut self) {
        /*ENDPOINT*/
    }
}
fn main() {
    lab218::V3_ARGS.set(flag("proof")).unwrap();
    if flag("extra"){lab218::close_part("unknown",true);}
    if flag("dup"){lab218::close_part("V1",true);}
    if flag("missing"){lab218::expect_part("unknown");}
    let mut c=Client{gpu:gpu::Fake{scene:Some(gpu::Scene{v3_probe:Some(gpu::Probe)})},trial:Some(())};
    // Force both sides of the linearization point. No sleeping or timing.
    let (permit,go)=std::sync::mpsc::channel();
    let (done,ack)=std::sync::mpsc::channel();
    let producer=std::thread::spawn(move || {
        go.recv().unwrap();
        if flag("before") || flag("after") || flag("race") {
            lab218::close_part("V1",false);
        }
        if flag("late-expect") {lab218::expect_part("unknown");}
        if flag("late-file") {lab218::close_part_artifacts("V1",true,&[("v1.frames.csv",1,0)]);}
        done.send(()).unwrap();
    });
    if flag("before") || flag("race") { permit.send(()).unwrap(); }
    if flag("before") { ack.recv().unwrap(); }
    c.finish();
    if !flag("before") && !flag("race") { permit.send(()).unwrap(); }
    producer.join().unwrap();
    lab218::trial_closed();
    if flag("late"){lab218::close_part("V1",true);}
    assert!(c.trial.is_none());
}
'''


def exercise(mix, joint, revision):
    mod=mix['mod.rs']
    registry=mix['lab218.rs']
    registry=registry[registry.index('type Artifact = '):registry.index('// --- map settle hand-off')]
    a=mod.index('if matches!(lab218::arm()',mod.index('if t.finished(now)'))
    b=mod.index('lab218::trial_closed();',a)+len('lab218::trial_closed();')
    render=mix['render.rs']
    method=render[render.index('pub(super) fn finalize_v3('):render.index('pub(super) fn abort_v3(')] if joint else ''
    source=SHIM.replace('/*REGISTRY*/',registry).replace('/*ENDPOINT*/',mod[a:b]).replace('/*JOINT*/',method)
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='R8-close-'))
    (root/'main.rs').write_text(source)
    binary=root/'cpu'
    subprocess.run([BIN/'rustc','--edition','2021',root/'main.rs','-o',binary],check=True)
    def produce(*args):
        return PREFIX+subprocess.run([binary,*args],capture_output=True,check=True).stderr
    def verify(raw,arm='VO',proof=False,want=False,expected_revision=6):
        opts=SimpleNamespace(mode='nora-stages',arm=arm,v3_proof=proof,v3_c03_revision=expected_revision)
        try:
            seal,_=HOST['ledger_receipt'](raw,opts,'CpuR8',1.,exited=True)
        except (RuntimeError, ValueError,TimeoutError):
            if want:
                raise
        else:
            check(want and seal=='0123456789abcdef','unexpected acceptance '+repr(raw))
            check(HOST['ledger_artifacts'](HOST['ledger_state'](raw),opts)=={},
                  'plain close_part must not certify artifact identity')
    verify(produce('VS'),'VS',want=True)
    verify(produce(),want=True)
    verify(produce('proof'),proof=True,want=joint)
    args=['proof'] if joint else []
    clean=produce(*args)
    start,done,part,public=clean.splitlines(keepends=True)
    check(part==b'V219 closed valid=true\n' and public.startswith(b'Duo219 closed '),'terminal order')
    # Empty artifact lists can pass syntax only. Even a complete name set
    # cannot pass the actual file-binding gate with the plain V1/V3 calls.
    fixture=root/'data'
    fixture.mkdir()
    expected=['nora219.json','flight.csv','route218.csv','nora.csv','v1.frames.csv','stages.csv']
    if joint:
        expected += ['v3.'+name+'.csv' for name in ['controls','frames','pages','rows','groups']]+['v3.seal']
    for name in expected:
        (fixture/name).write_bytes(b'placeholder')
    opts=SimpleNamespace(mode='nora-stages',arm='VO',v3_proof=joint,v3_c03_revision=6)
    try:
        HOST['ledger_files'](fixture,opts,'CpuR8','0123456789abcdef',HOST['ledger_state'](clean))
    except ValueError as e:
        check('Missing, stale or incomplete final ledger' in str(e),'unexpected file guard')
    else:
        raise AssertionError('plain registration accepted as file proof')
    bad=[start+done+public,start+done+part,start+done+public+part,clean+public,
         clean+part,clean[:-1],clean.replace(b'"schema":2',b'"schema":3'),
         clean.replace(b'"lock":"ok"',b'"lock":"poisoned"'),
         clean.replace(b'CpuR8',b'other'),clean.replace(b'rows=690',b'rows=689'),
         clean.replace(b'"ok":true',b'"ok":false',1)]
    for unknown in (5,7,8,True):
        verify(clean,proof=joint,expected_revision=unknown)
    bad.append(clean.replace(b'"schema":2',b'"schema":2,"future":true'))
    if revision==8:
        bad.append(clean.replace(b'"unexpected":[]',b'"unexpected":["X"]'))
        legacy=clean.replace(b',"unexpected":[]',b'')
        check(legacy!=clean,'missing unexpected marker in R8 fixture')
        bad.append(legacy)
        unbound=b'Duo219 unbound {"seq":1,"library":1}\n'
        bad.extend([start+unbound+done+part+public,clean+unbound,clean+unbound[:-1],
                    clean+b'embedded '+unbound])
    bad.extend(produce(*args,which) for which in ('extra','dup','late','missing','fail1'))
    for which in ('before','after','race','late-expect','late-file'):
        raw=produce(*args,which)
        check(raw.count(b'Duo219 closed ')==1,'duplicate public close '+which)
        invalid=b'"valid":false' in raw
        stale=b'Duo219 stale ' in raw
        if which=='before':
            check(invalid and not stale,'pre-close failure not recorded')
        elif which!='race':
            check(stale and not invalid,'post-close mutation not reported '+which)
        else:
            check(invalid != stale,'race not serialized')
        bad.append(raw)
    if joint:
        bad.extend([produce('proof','fail3'),produce()])
    for raw in bad:
        verify(raw,proof=joint)
    print('CPU finalizer joint=',joint,f'real call sites, C03 R{revision} registry and I2 R8 double-close parser (schema 2, c03=6); 4 wrong revision values and',
          len(bad),'invalid traces blocked; empty artifact binding refused, before/after/race and late declaration refused, missing unexpected and unbound (early/late/partial/embedded) refused, simulated only')


if __name__=='__main__':
    compose.verify(revision=6)
    compose.verify(exercise,8)
