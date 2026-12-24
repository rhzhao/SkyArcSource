"""Exercise real C03 registration and V1/V3 terminal code on a tiny CPU fixture."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import collector
from check_collect import START,DONE,CLOSE,MODE,RUN,SEAL,reject
from check_cpu import RUST,part
import check_joint as j
import patch

PREV=j.D/'reviews/R5/05/input/V1'
SKELETON=r'''
#![allow(dead_code)]
fn arg(i:usize)->String { std::env::args().nth(i).unwrap() }
fn yes(k:&str)->bool {arg(4)==k}
mod lab218 {
    #[derive(Clone,Copy)]
    pub enum Arm {A,VS,VO}
    pub fn arm()->Arm {match requested(){"VS"=>Arm::VS,"VO"=>Arm::VO,_=>Arm::A}}
    fn requested()->&'static str {match super::arg(1).as_str(){"VS"=>"VS","VO"=>"VO",_=>"A"}}
    fn actual()->String {if super::yes("mixed"){"A".into()}else{requested().into()}}
    fn seal()->String {"7777777777777777".into()}
    pub static V3_ARGS:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    // ESCAPE
    // REGISTRY
}
mod geometry {pub mod v219 { pub fn finish()->bool {!crate::yes("v1bad")} }}
mod v3 {
    pub fn launched()->bool {super::arg(3)=="yes"}
    pub fn requested()->bool {launched()}
    pub fn abort(_: &str) {}
}
mod render {
    pub struct Mock {pub scene:Option<Scene>}
    pub struct Scene {pub v3_probe:Option<Probe>}
    impl Scene {fn v3_close(&mut self,_:&str){}}
    pub struct Probe;
    impl Probe {
        fn publish(&mut self,ok:bool)->Result<(),String>{
            if ok && !crate::yes("v3bad"){Ok(())}else{Err("fake failure".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    impl Mock {
        // FINALIZE
    }
}
struct Harness {trial:Option<()>,gpu:render::Mock}
impl Harness {
    fn archived(&mut self) {
        // ARCHIVED
    }
    fn standalone(&mut self) {
        // STANDALONE
    }
    fn joint(&mut self) {
        // JOINT
    }
}
fn main(){
    lab218::V3_ARGS.set(v3::launched()).unwrap();
    let probe=(!yes("no-probe")).then_some(render::Probe);
    let mut h=Harness{trial:Some(()),gpu:render::Mock{scene:Some(render::Scene{v3_probe:probe})}};
    if yes("extra"){lab218::close_part("foreign",true);}
    if yes("duplicate"){lab218::close_part("V1",true);}
    if yes("prior"){lab218::trial_closed();}
    if yes("missing"){lab218::expect_part("other");}
    if yes("unregistered"){h.archived()}else if arg(2)=="joint"{h.joint()}else{h.standalone()}
    assert!(h.trial.is_none());
    if yes("late_expect"){lab218::expect_part("too-late");}
    if yes("late_files"){lab218::close_part_artifacts("V3",true,&[("late",1,0)]);}
    if yes("late"){lab218::close_part("V1",true);}
    lab218::trial_closed(); // exact-once C03 guard
}
'''


def extract(c03):
    source=j.before(c03,gp=False)
    lab=source['lab218.rs']
    def body(s):
        return part(s,'if t.finished(now) {','                    self.action(Action::Home);').split('{',1)[1]
    _,edits=j.load(j.V3).prepare(source.__getitem__)
    chunks=dict(ESCAPE=part(lab,'fn json_escape(s: &str)','// --- opt-in load'),
                REGISTRY=part(lab,'type Artifact = ','// --- map settle'),
                FINALIZE=part(edits['render.rs'],'    pub(super) fn finalize_v3','    pub(super) fn abort_v3'),
                ARCHIVED=body(j.load(PREV).finish_hook(source['mod.rs'])),
                STANDALONE=body(patch.finish_hook(source['mod.rs'],source['trial.rs'])),
                JOINT=body(edits['mod.rs']))
    s=SKELETON
    for name,block in chunks.items():
        s=patch._once(s,'// '+name,block)
    return s


def exercise(root,c03):
    r6=c03!=j.C03
    key={j.C03:'R5',j.C6:'R6',j.C7:'R7'}[c03]
    source=root/(key+'.rs')
    source.write_text(extract(c03))
    binary=root/key
    subprocess.run([RUST/'rustc','--edition=2021',source,'-o',binary],check=True,cwd=root)
    peer=runpy.run_path(str(j.V3/'host_hooks.py'))['guard']()
    i2=runpy.run_path(str(j.I2_SRC/'ledger_guard.py'))
    i27=runpy.run_path(str(j.C7.parent/'I2/ledger_guard.py'))
    gates=[collector.ledger_receipt,peer['ledger_receipt'],i2['ledger_receipt'],i27['ledger_receipt']]
    count=0
    for arm,joint,proof,case in [
        ('A',False,False,'ok'),('A',True,False,'ok'),
        ('VS',False,False,'ok'),('VO',False,False,'ok'),
        ('VS',True,False,'ok'),('VO',True,False,'ok'),('VO',True,True,'ok'),
        ('VS',False,False,'v1bad'),('VO',True,True,'v1bad'),('VO',True,True,'v3bad'),
        ('VO',True,True,'no-probe'),('VO',False,True,'missing-v3'),
        ('VS',False,False,'unregistered'),('VS',False,False,'duplicate'),('VO',True,True,'missing'),
        ('VO',True,True,'prior'),('VO',True,True,'late'),
        ('VO',True,True,'mixed'),('VS',False,False,'extra')]+([('VO',True,True,'late_expect'),('VO',True,True,'late_files')] if c03==j.C7 else []):
        args=[binary,arm,'joint' if joint else 'standalone','yes' if proof else 'no',case]
        r=subprocess.run(args,cwd=root,check=True,capture_output=True)
        assert not r.stdout
        raw=(START+DONE).encode()+r.stderr
        assert raw.count(b'Duo219 closed ')==1
        state=collector.ledger_state(raw)
        assert state['schema']==2 and ('unexpected' in state)==r6 and state['seal']==SEAL
        assert state['expected']==(['other'] if case=='missing' else [])+([] if arm=='A' else ['V1'])+(['V3'] if proof else [])
        if arm=='A':
            assert state['valid'] and state['parts']==[] and b'V219 closed' not in raw
            print(key,arm,joint,'A registrations=0, public once')
            continue
        assert raw.count(b'V219 closed')==1
        if case=='unregistered':
            assert state['missing']==['V1'] and not state['valid'] and state['registered']==0
            assert raw.startswith((START+DONE+CLOSE).encode())
            old=runpy.run_path(str(PREV/'collector.py'))['barrier']
            assert old(raw.decode(),MODE,RUN,4,8,True)==(True,8)
            print(key,'frozen R5 V1 hook + R5 host wrongly allow this CPU receipt:',r.stderr.decode().strip())
        if case=='extra':
            assert state['valid'] is (not r6)
            if r6: assert state['unexpected']==['foreign']
        if case=='missing-v3':
            assert state['missing']==['V3'] and CLOSE.encode() in raw
        if case=='duplicate': assert state['duplicate']==['V1']
        if case=='late_expect': assert b'Duo219 stale expect_part ' in raw and state['valid']
        if case in ('late','late_files'): assert b'Duo219 stale close_part ' in raw and state['valid']
        if case in ('v1bad','v3bad','no-probe'):
            assert not state['valid'] and not state['parts'][-1]['ok']
            assert (case=='v1bad')==(not state['parts'][0]['ok'])
        opts=SimpleNamespace(mode=MODE,arm=arm,v3_proof=proof,v3_c03_revision=6 if r6 else 5)
        for gate in gates:
            if case=='ok':
                assert gate(raw,opts,RUN,4,8,True)==(SEAL,8)
            else:
                reject(gate,raw,opts,RUN,4,8,True)
        count+=1
        print(key,arm,'joint' if joint else 'alone',proof,case,'C03 valid',state['valid'],
              'registered',state['registered'],'4 terminal checks only',('allow' if case=='ok' else 'reject'))
    assert count==(19 if c03==j.C7 else 17)


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_registry.py')
    os.environ['TMPDIR']=str(j.HERE/'tmp')
    root=Path(tempfile.mkdtemp(dir=j.HERE/'tmp',prefix='registry-'))
    exercise(root,j.C03)
    exercise(root,j.C6)
    exercise(root,j.C7)
    print('C03 R5/R6/R7 registry x 19/19/21 CPU scenarios. Real terminal blocks. Mock finish/publish and input selectors only.')
