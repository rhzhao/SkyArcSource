"""Exercise the real R6 finish blocks and R5 registry on CPU, with stubbed V results."""
from pathlib import Path
from types import SimpleNamespace
import hashlib,json,os,runpy,subprocess,tempfile
import ledger_guard as L
from selftest import HERE,FMT
from patch import D

V1=runpy.run_path(str(D/'jobs/05/R6/V1/collector.py'))
V3=runpy.run_path(str(D/'jobs/05/R6/V3/host_hooks.py'))
VERIFY=runpy.run_path(str(D/'jobs/05/R6/V3/verify.py'))
RUST=r'''
#![allow(dead_code,unused_variables,unused_imports)]
fn flag(k:&str)->bool {std::env::args().any(|a| a==k)}
mod lab218 {
    use super::flag;
    pub(super) enum Arm { VS, VO, A }
    pub(super) fn arm()->Arm {if flag("VS"){Arm::VS}else if flag("VO"){Arm::VO}else{Arm::A}}
    fn requested()->&'static str {match arm(){Arm::VS=>"VS",Arm::VO=>"VO",_=>"A"}}
    fn actual()->String{requested().into()}
    fn seal()->String{"7777777777777777".into()}
    fn json_escape(s:&str)->String{s.to_owned()}
    pub(super) static V3_ARGS:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    // REGISTRY
}
mod geometry {pub(super) mod v219 {pub(crate) fn finish()->bool{!crate::flag("fail1")}}}
mod v3 {
    pub(super) fn launched()->bool{crate::flag("proof") && !crate::flag("missing3")}
    pub(super) fn requested()->bool{launched()}
    pub(super) fn abort(_: &str){}
}
mod render {
    struct Probe;
    impl Probe {
        fn publish(&mut self,v1_ok:bool)->Result<(),String>{
            if v1_ok && !crate::flag("fail3"){Ok(())}else{Err("mock".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    struct Scene{v3_probe:Option<Probe>}
    impl Scene{fn v3_close(&mut self,_:&str){}}
    pub(super) struct Gpu{scene:Option<Scene>}
    impl Gpu {
        pub(super) fn new()->Self{ Self{scene:Some(Scene{v3_probe:Some(Probe)})} }
        // FINALIZER
    }
}
struct Trial;
impl Trial {fn finished(&mut self,_:())->bool{eprintln!("Duo done rows=690 interrupted=false");true}}
enum Action {Home}
struct Client{trial:Option<Trial>,gpu:render::Gpu}
impl Client{
    fn action(&mut self,_:Action){}
    fn end(&mut self){
        let t=self.trial.as_mut().unwrap();
        let now=();
        // FINISH
    }
}
fn main(){
    lab218::V3_ARGS.set(flag("proof")).unwrap();
    eprintln!("Duo start mode=nora-stages run=one-run legs=1");
    if flag("duplicate"){lab218::close_part("V1",true)}
    if flag("unknown"){lab218::close_part("unrequested",true)}
    Client{trial:Some(Trial),gpu:render::Gpu::new()}.end();
    if flag("late"){lab218::close_part("V1",false)}
}
'''


def exercise(mix,joint):
    for revision,reg in [(5,mix['lab218.rs']),(6,(HERE.parent/'C03/src/lab218_tail.rs').read_text())]:
        test_registry(mix,joint,revision,reg)


def test_registry(mix,joint,revision,reg):
    reg=reg[reg.index('type Artifact ='):reg.index('// --- map settle hand-off')]
    block=mix['mod.rs']
    block=block[block.index('                if t.finished(now) {'):]
    block=block[:block.index('\n                }')+18]
    assert block.strip().endswith('}') and block.count('lab218::trial_closed()')==1
    finalizer=''
    if joint:
        text=mix['render.rs']
        finalizer=text[text.index('    pub(super) fn finalize_v3'):text.index('    pub(super) fn abort_v3')]
    code=RUST.replace('// REGISTRY',reg).replace('// FINALIZER',finalizer).replace('// FINISH',block)
    assert hashlib.sha256((HERE/'duo-nora.py').read_bytes()).hexdigest()==VERIFY['I2_SHA']
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as path:
        temp=Path(path)
        env=dict(os.environ,HOME=path,TMPDIR=path,CLANG_MODULE_CACHE_PATH=str(temp/'clang'))
        src=temp/'check.rs'
        src.write_text(code)
        subprocess.run([Path(FMT).with_name('rustc'),'--edition','2021',src,'-o',temp/'check'],env=env,check=True)
        cases=[('VS',False,''),('VO',False,''),('VO',True,''),('VO',False,'fail1'),
               ('VO',True,'fail3'),('VO',True,'missing3'),('VS',False,'late'),
               ('VS',False,'duplicate'),('VO',False,'unknown'),('VO',True,'fail1')]
        for arm,proof,fault in cases:
            raw=subprocess.run([temp/'check',arm,'proof' if proof else 'bare',fault],env=env,
                               check=True,stderr=subprocess.PIPE).stderr
            state=L.ledger_state(raw)
            assert ('unexpected' in state)==(revision==6)
            expected=['V1','V3'] if proof else ['V1']
            want=not fault and (not proof or joint)
            assert state['expected']==expected
            assert raw.count(b'V219 closed ')==raw.count(b'Duo219 closed ')==1
            assert raw.index(b'Duo done ')<raw.index(b'V219 closed ')<raw.index(b'Duo219 closed ')
            opts=SimpleNamespace(arm=arm,mode='nora-stages',v3_proof=proof,v3_c03_revision=revision)
            for check in (lambda:L.ledger_receipt(raw,opts,'one-run',0,exited=True)[0] is not None,
                          lambda:V1['barrier'](raw,opts.mode,'one-run',0,exited=True,arm=arm,proof=proof)[0],
                          lambda:V3['barrier'](raw,opts.mode,'one-run',0,exited=True,arm=arm,proof=proof)[0]):
                try:
                    valid=check()
                except (ValueError,RuntimeError):
                    valid=False
                assert valid==want,(arm,proof,fault,raw)
            if want:
                assert [p['name'] for p in state['parts']]==expected and all(not p['artifacts'] for p in state['parts'])
                opts.v3_c03_revision=11-revision
                try:
                    L.ledger_receipt(raw,opts,'one-run',0,exited=True)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Revision mismatch accepted')
                print('R6 sample joint=',joint,raw.decode().strip().splitlines()[-1])
        print('CPU R6 finish, C03 revision',revision,'I2/V1/V3 readers agree on 10 cases. joint=',joint,'V3 pin matches')
