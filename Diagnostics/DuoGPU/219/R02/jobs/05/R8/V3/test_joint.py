"""CPU only. Execute the actual C03 registry, V3 finalizer and mod.rs join.
Trial, device, V1 verdict, V3 publish and scene are local stand-ins.
"""
import json
import difflib
from pathlib import Path
import runpy
import tempfile
import subprocess
import static_check as sc
import patch
import host_hooks

NEXT=sc.OPS7/'C03'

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
 if has("late-expect"){lab218::expect_part("V1")}
 if has("late-artifacts"){lab218::close_part_artifacts("V3",true,&[])}
 lab218::trial_closed();
}
'''
    src=sc.OUT/('joint'+name+'.rs')
    src.write_text(code)
    exe=src.with_suffix('')
    subprocess.run(['rustc','--edition','2021',src,'-o',exe],check=True)
    for arm,proof,case in [('A',False,''),('VS',False,''),('VO',False,''),('VO',True,''),
                           ('VO',False,'bad1')]+[('VO',True,k) for k in
                           ('bad1','bad3','aborted','lost','absent','late','duplicate','extra')]+([('VO',True,x) for x in ('late-expect','late-artifacts')] if name=='R7' else []):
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
        if case.startswith('late'):assert b'Duo219 stale ' in raw
        if case not in ('duplicate','extra'):
            assert [p['name'] for p in state['parts']]==(['V1','V3'] if proof else ['V1'])
        if case in ('bad1','bad3','aborted','lost','absent','duplicate'):assert not state['valid']
        if case=='extra' and 'unexpected' in state:assert not state['valid'] and state['unexpected']==['X']
        try:ok=host_hooks.barrier(raw,'nora-stages','fixture',0,arm=arm,proof=proof,c03=5 if name=='R5' else 6)[0]
        except (ValueError,RuntimeError):ok=False
        assert ok==bool(not case),(name,case,raw)
        if not case:
            assert all(not p['artifacts'] for p in state['parts'])
            if proof:print(name,public[0].decode())
    print(name,'actual close registry + joint hooks: A unchanged, VS/VO/VO proof log only, empty artifacts block files,',11 if name=='R7' else 9,'negatives rejected')

def check():
    b=sc.before(False)
    mutants(b)
    for vb,vm in ((False,False),(True,False),(False,True)):
        f=sc.plan(vb,vm)
        order(f['mod.rs'],f['render.rs'])
    exercise('R5',b)

def reversible(before,after):
    """Forward/reverse actual text diff in a private scratch tree."""
    changed={n for n in after if before.get(n)!=after[n]}
    chunks=[]
    for n in sorted(changed):
        old=before.get(n,'')
        chunks.extend(difflib.unified_diff(old.splitlines(True),after[n].splitlines(True),
                      fromfile='a/'+n if old else '/dev/null',tofile='b/'+n))
    with tempfile.TemporaryDirectory(dir=sc.OUT,prefix='roundtrip-') as folder:
        root=Path(folder)
        for n in changed & before.keys():(root/n).write_text(before[n])
        for flags,expected in [([],after),(['-R'],before)]:
            subprocess.run(['patch','-s','-f','-E','-p1']+flags,cwd=root,check=True,
                           input=''.join(chunks).encode())
            assert {p.name:p.read_text() for p in root.iterdir()}=={n:expected[n] for n in changed & expected.keys()}


def observe(f):
    # Only C03's actual code and I2's optional text patch. This never calls
    # a real render function or assumes an encoded program was submitted.
    ordered(f['pipeline.rs'],[
        'let mut p = Self::picked(lib, a, |src| Self::compile(d, rt, src))?;',
        'p.seq219 = super::lab218::next_programs_seq();','p.gen219 = super::lab218::build_gen();',
        'seq219: 0,','gen219: 0,','post: make(d, &post, "vs", "fs", false)?,'])
    ordered(f['scene.rs'],['super::lab218::build_begin();','self.experiment218.seq = pipes.seq219;',
                           'self.experiment218.gen = pipes.gen219;','super::lab218::note_use(&self.experiment218);'])
    lab=f['lab218.rs']
    for name in ('static THIS_GEN:', 'fn use_dropped(', 'fn use_submitted(', 'fn installed('):
        assert lab.count(name)==1,name
    i2=sc.OPS7/'I2'
    motion=runpy.run_path(str(i2/'motion_patch.py'))['transform']
    assert motion(motion(f['trial.rs']),True)==f['trial.rs']
    mapping=runpy.run_path(str(i2/'map_patch.py'))
    use=runpy.run_path(str(i2/'use_patch.py'))['transform']
    with_map=f.copy()
    for rel in mapping['FILES']:
        if rel==mapping['HOST']:continue
        n=Path(rel).name
        with_map[n]=mapping['transform'](rel,f[n])
        assert mapping['transform'](rel,with_map[n],True)==f[n]
    for r in [f['render.rs'],with_map['render.rs']]:
        observed=use(r)
        ordered(observed,['let build219 = super::lab218::build_gen();','tx.send((scene, build219))',
                          'Ok((s, _build219))','scene.display_queue(&self.q);',
                          'super::lab218::installed(_build219);','super::lab218::use_dropped(&scene.experiment218);',
                          'scene.cancel_uploads(cmd);','// I2-219 submission','super::lab218::use_submitted(&scene.experiment218);'])
        assert observed[observed.index('// I2-219 submission'):observed.index('super::lab218::use_submitted(')].count('cmd.commit();')==1
        assert use(observed,True)==r
        try:use(observed)
        except ValueError:pass
        else:raise AssertionError('duplicate I2 observation')


def variants(b,vb,r7):
    for name,op in ([('VB',lambda read:patch.prepare(read,True))] if vb else
                    [('VA',patch.prepare),('VM',sc.merge_probe.prepare)]):
        a,e=op(b.__getitem__)
        f={**b,**a,**e}
        order(f['mod.rs'],f['render.rs'])
        assert b['scene.rs'][b['scene.rs'].index('// V219 city begin'):b['scene.rs'].index('// V219 city end')] in f['scene.rs']
        assert f['v219.rs'].count('EDGE_ENABLED: bool = false')==1
        assert f['scene.rs'].count(patch.MAIN)==1
        if r7:observe(f)
        reversible(b,f)
        print(name,'unique ordered hooks and byte-exact +/-', 'I2 use + motion/map reversed' if r7 else '')


def overlay_only(b):
    """Only V2's independently pinned opt-in text adapter. No fallback for _adapter."""
    import hashlib,sys
    from unittest.mock import patch as module_patch
    owner=sc.PEER/'V2'
    g5=owner/'g5.py'
    digest=hashlib.sha256(g5.read_bytes()).hexdigest()
    assert digest=='c8d3abaea71b355daf72f931cec95c7b71d0431c7dc6a91de85614551ab251a0'
    v2=sc.module(owner)
    with module_patch.dict(sys.modules,{'patch':v2}):
        adapter=runpy.run_path(str(g5))
    assert adapter['patch'] is v2
    for old,new in [('gp.fine(', 'gp.bad('),('0..m.cut','1..m.cut'),('impl Scene {','impl Scene  {')]:
        assert old in b['scene.rs']
        try:adapter['plan']({**b,'scene.rs':b['scene.rs'].replace(old,new,1)})
        except ValueError:pass
        else:raise AssertionError('wrong V2 preimage')
    vb={**b,**adapter['plan'](b),**{n:(owner/n).read_text() for n in v2.SOURCES}}
    assert v2._terrain(b['scene.rs'])==v2._terrain(vb['scene.rs'])
    assert v2._terrain(vb['scene.rs']).count(adapter['TELEMETRY'])==1
    assert vb['scene.rs'].count(adapter['TELEMETRY'])==b['scene.rs'].count(adapter['TELEMETRY'])
    print('G1 fine blocks main terrain 1, whole scene unchanged',b['scene.rs'].count(adapter['TELEMETRY']))
    reversible(b,vb)
    print('Separate V2 g5.py',digest,'preimage',adapter['SCENE'],'3 mutations rejected')
    variants(vb,True,True)


def compatibility():
    import hashlib
    for p in [NEXT/'patch.py',NEXT/'src/lab218_tail.rs',*sorted((NEXT/'src/edits').iterdir()),
              sc.OPS7/'I2/use_patch.py',sc.G1/'patch.py',sc.G1_5/'patch.py']:
        print(hashlib.sha256(p.read_bytes()).hexdigest(),str(p.relative_to(sc.D)))
    print('R6 frozen C03, G1 absent')
    exercise('R6',sc.before(False,c03_path=sc.OPS/'C03',gp=False))
    for vb in (False,True):variants(sc.before(vb,c03_path=sc.OPS/'C03',gp=False),vb,False)
    for g in (sc.G1,sc.G1_5):
        try:sc.before(False,c03_path=sc.OPS/'C03',g1_path=g)
        except ValueError as e:
            assert 'GP219 anchor count 0' in str(e) and 'post: make' in str(e)
            print('R6 blocked before V3',g.relative_to(sc.D),e)
        else:raise AssertionError('R6 reference did not reproduce the blocked anchor')
    base=sc.r7_base(False,gp=False)
    exercise('R7',base)
    for g in (None,sc.G1,sc.G1_5):
        print('R7 real C03',g.relative_to(sc.D) if g else 'G1 absent')
        b=sc.r7_base(False,gp=bool(g),g1_path=g or sc.G1)
        if g:reversible(base,b)
        standalone=sc.module(sc.PEER/'V1').finish_hook(b['mod.rs'],b['trial.rs'])
        ordered(standalone,['geometry::v219::finish();','lab218::close_part("V1", v1_ok);',
                            'V219 closed valid={v1_ok}','lab218::trial_closed();'])
        variants(b,False,True)
        try:vb=sc.r7_base(True,gp=bool(g),g1_path=g or sc.G1)
        except ValueError as e:
            if g!=sc.G1_5 or str(e)!='V2: main terrain differs from 218':raise
            terrain=sc.module(sc.PEER/'V2')._terrain
            diff=list(difflib.unified_diff(terrain((sc.BASE/'scene.rs').read_text()).splitlines(),
                                          terrain(b['scene.rs']).splitlines(),n=0))
            assert len(diff)==7 and 'gp219_pass' in diff[3] and 'gp.fine(' in diff[4]
            print('VB BLOCKED before V3',e,'\n'+'\n'.join(diff))
            overlay_only(b)
        else:variants(vb,True,True)

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--compat']:compatibility()
    else:check()
