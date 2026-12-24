"""CPU only. Execute the actual C03 registry, V3 finalizer and mod.rs join.
Trial, device, V1 verdict, V3 publish and scene are local stand-ins.
"""
import json
import subprocess
import static_check as sc
import patch
import host_hooks

NEXT=sc.D/'jobs/01/R7/C03'

def section(text,start,stop):
    i=text.index(start)
    return text[i:text.index(stop,i)]

def ordered(text,tokens):
    at=-1
    for k in tokens:
        assert text.count(k)==1 and text.index(k)>at,k
        at=text.index(k)

def order(m,r):
    one='lab218::close_part("V1", v1_ok);'
    three='lab218::close_part("V3", valid);'
    end='lab218::trial_closed();'
    ordered(m,['if t.finished(now)', 'geometry::v219::finish();',one,'self.gpu.finalize_v3(v1_ok);',end])
    ordered(r,['fn finalize_v3(', 'probe.publish(v1_ok)', 'V219 closed valid={valid}',three])
    assert all((m+r).count(k)==1 for k in (one,three,end,'V219 closed valid='))
    assert m.index(end)<m.index('self.action(Action::Home);',m.index('if t.finished(now)'))

def mutants(b):
    def reject(**kw):
        try:patch.prepare({**b,**kw}.__getitem__)
        except ValueError:return
        raise AssertionError('accepted altered joint endpoint')
    gate='Duration::from_millis(800)'
    t=b['trial.rs']
    for broken in [t.replace(gate,'Duration::from_millis(799)'),t.replace(gate,'Duration::from_secs(1)'),
                   t.replace('if now.duration_since','if false && now.duration_since'),
                   t.replace('match self.flush()','self.flush().unwrap(); match self.flush()'),
                   t.replace('return false;\n        }\n        super::stages::reset();','return true;\n        }\n        super::stages::reset();')]:
        assert broken!=t
        reject(**{'trial.rs':broken})
    raised=t.replace(gate,'Duration::from_millis(950)')
    assert patch.check_grace(raised)==950
    patch.prepare({**b,'trial.rs':raised}.__getitem__)
    end='lab218::trial_closed();'
    for x in ('',end+end,'lab218::close_part("V1",true);'+end,'lab218::close_part("V3",true);'+end):
        reject(**{'mod.rs':b['mod.rs'].replace(end,x)})
    v1=sc.module(sc.PEER/'V1')
    standalone=v1.finish_hook(b['mod.rs'],t)
    ordered(standalone,['geometry::v219::finish();','lab218::close_part("V1", v1_ok);',
                        'V219 closed valid={v1_ok}','lab218::trial_closed();'])
    reject(**{'mod.rs':standalone})
    print('5 trial and 5 registration mutants refused. 950 ms accepted. V1-alone endpoint ordered.')

def exercise(name,b):
    a,e=patch.prepare(b.__getitem__)
    f={**b,**a,**e}
    m,r,lab=f['mod.rs'],f['render.rs'],f['lab218.rs']
    order(m,r)
    init=section(lab,'use std::sync::OnceLock;', '\n#[derive(Debug,Default,Clone,Copy)]')
    req=section(lab,'pub(super) fn requested()', '\n')
    escape=section(lab,'fn json_escape(', '// --- opt-in')
    close=section(lab,'type Artifact =','// --- map settle')
    joint=section(m,'if t.finished(now) {','                return;')
    final=section(r,'    pub(super) fn finalize_v3(', '    pub(super) fn abort_v3(')
    code='''#![allow(unused)]
mod lab218 {
mod table {pub const STATE:&str="fixture";}
fn diag_init(_: &[String]){}
fn actual()->String{arm().name().to_owned()}
fn seal()->String{"7777777777777777".into()}
'''+init+req+escape+close+'''
}
fn has(key:&str)->bool{std::env::args().any(|s|s==key)}
mod geometry {pub mod v219 {pub fn finish()->bool{!crate::has("bad1")}}}
mod v3 {
    pub fn launched()->bool{crate::has("--v3-proof") || crate::has("--v3-hiz")}
    pub fn requested()->bool{launched()&&!crate::has("aborted")}
    pub fn abort(_:&str){}
}
mod render {
    struct Probe;
    impl Probe{
        fn publish(&mut self,v1_ok:bool)->Result<(),String>{
            if v1_ok&&!crate::has("bad3"){Ok(())}else{Err("bad".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    struct Scene{v3_probe:Option<Probe>}
    impl Scene{fn v3_close(&mut self,_:&str){}}
    pub struct Renderer{scene:Option<Scene>}
    impl Renderer{
    pub fn new()->Self{Self{scene:(!crate::has("lost")).then_some(Scene{v3_probe:(!crate::has("absent")).then_some(Probe)})}}
'''+final+'''
    }
}
enum Action{Home}
struct Trial;
impl Trial{
 fn finished(&self,_:())->bool{
  eprintln!("Duo start mode=nora-stages run=fixture legs=1");
  eprintln!("Duo done rows=690 interrupted=false"); true
 }
}
struct App{gpu:render::Renderer,trial:Option<Trial>}
impl App{
 fn action(&mut self,_:Action){}
 fn tick(&mut self){
 let now=(); let t=self.trial.as_ref().unwrap();
'''+joint+'''
 }
}
fn main(){
 lab218::init(&std::env::args().collect::<Vec<_>>(),true);
 if has("duplicate"){lab218::close_part("V1",true)}
 if has("extra"){lab218::close_part("X",true)}
 App{gpu:render::Renderer::new(),trial:Some(Trial)}.tick();
 if has("late"){lab218::close_part("V3",true)}
 lab218::trial_closed();
}
'''
    src=sc.OUT/('joint'+name+'.rs')
    src.write_text(code)
    exe=src.with_suffix('')
    subprocess.run(['rustc','--edition','2021',src,'-o',exe],check=True)
    for arm,proof,case in [('A',False,''),('VS',False,''),('VO',False,''),('VO',True,''),
                           ('VO',False,'bad1')]+[('VO',True,k) for k in
                           ('bad1','bad3','aborted','lost','absent','late','duplicate','extra')]:
        argv=[exe,'--experiment219',arm,case]+(['--v3-proof'] if proof else [])
        raw=subprocess.run(argv,capture_output=True,check=True).stderr
        lines=raw.splitlines()
        public=[x for x in lines if x.startswith(b'Duo219 closed ')]
        assert len(public)==1
        state=json.loads(public[0][14:])
        assert state['schema']==2 and state['actual']==state['requested']==arm
        if arm=='A':
            assert b'V219 closed' not in raw and state['valid'] and not state['registered']
            continue
        assert raw.index(b'Duo done')<raw.index(b'V219 closed')<raw.index(b'Duo219 closed')
        if case not in ('duplicate','extra'):
            assert [p['name'] for p in state['parts']]==(['V1','V3'] if proof else ['V1'])
        if case in ('bad1','bad3','aborted','lost','absent','duplicate'):assert not state['valid']
        if case=='extra' and 'unexpected' in state:assert not state['valid'] and state['unexpected']==['X']
        try:ok=host_hooks.barrier(raw,'nora-stages','fixture',0,arm=arm,proof=proof,c03=5 if name=='R5' else 6)[0]
        except (ValueError,RuntimeError):ok=False
        assert ok==bool(not case),(name,case,raw)
        if not case and proof: print(name,public[0].decode())
    print(name,'actual close registry + joint hooks: A unchanged, VS/VO/VO proof accepted, 9 negatives rejected')

def check():
    b=sc.before(False)
    mutants(b)
    for vb,vm in ((False,False),(True,False),(False,True)):
        f=sc.plan(vb,vm)
        order(f['mod.rs'],f['render.rs'])
    exercise('R5',b)

def compatibility():
    # Separate probe on newer C03. Do not mutate the frozen input or mix drafts into the overlays.
    from hashlib import sha256
    for p in [NEXT/'patch.py',NEXT/'src/lab218_tail.rs',*sorted((NEXT/'src/edits').iterdir())]:
        print('compat-only',sha256(p.read_bytes()).hexdigest(),str(p.relative_to(sc.D)))
    b=sc.before(False,c03_path=NEXT,gp=False)
    exercise('R6',b)
    for vb in (False,True):
        pre=sc.before(vb,c03_path=NEXT,gp=False)
        for transform in ([lambda r:patch.prepare(r,True)] if vb else [patch.prepare,sc.merge_probe.prepare]):
            _,e=transform(pre.__getitem__)
            order(e['mod.rs'],e['render.rs'])
    print('C03 R6 standalone V3 path VA/VM/VB without optional G1: ordered')
    # G1 still pins the final post initializer. Reproduce the conflict as a
    # negative control, then move just the two literal zeros in memory to
    # identify the anchor. No proposed public edit is installed or exported.
    try:
        b=sc.before(False,c03_path=NEXT)
    except ValueError as exc:
        post='            post: make(d, &post, "vs", "fs", false)?,\n'
        zeros='            seq219: 0,\n            gen219: 0,\n'
        if str(exc)!=f"GP219 anchor count 0 for {(post+'        })')!r}":raise
        print('BLOCKED exact R6 with G1:',exc)
        b=sc.before(False,c03_path=NEXT,gp=False)
        b['pipeline.rs']=patch.one(b['pipeline.rs'],post+zeros,zeros+post)
        b=sc.module(sc.D/'jobs/02/R3/G1').host_sources(b,g3=True,gc3=True)
        _,e=patch.prepare(b.__getitem__)
        order(e['mod.rs'],e['render.rs'])
        print('Counterfactual only: moving two zero initializers before post in RAM restores G1 -> V3 anchors')
    else:
        _,e=patch.prepare(b.__getitem__)
        order(e['mod.rs'],e['render.rs'])
        print('C03 R6 with G1: ordered')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--compat']:compatibility()
    else:check()
