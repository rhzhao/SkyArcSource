"""Read-only composition using frozen upstream hooks and R6 peer sources. No apply."""
from pathlib import Path
import importlib.util
import runpy
import sys

import frames
import patch
from assemble import HERE,D,A,reject,sha
from check_cpu import I2

SRC=A/patch.APPLE
R3=D/'reviews/R3'
OPS=D/'reviews/R5/01/input'
I2_SRC=OPS/'I2'
C03=OPS/'C03'
V3=HERE.parent/'V3'


def load(folder):
    spec=importlib.util.spec_from_file_location('peer_'+folder.name,folder/'patch.py')
    peer=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(peer)
    return peer


def before(c03_path=C03,gp=True):
    i2,i1,c03,g1=map(load,[I2_SRC,OPS/'I1',c03_path,R3/'02/input/G1'])
    names={'lab218.rs','trial.rs','mod.rs','render.rs','geometry.rs','scene.rs','pipeline.rs','host.rs','inputs.rs','notes.rs'}
    names.update(n for n,_,_ in g1.host_edits()+g1.installed_edits())
    src={n:(SRC/n).read_text() for n in names}
    assert i2.RENDER not in i2.FILES
    src['trial.rs']=i2.transform(i2.TRIAL,src['trial.rs'])
    assert src['trial.rs']==(I2/'trial.rs').read_text()
    src['ui.rs']=i1.transform('ui.rs',(SRC/'ui.rs').read_text(),False)
    src.update({p.name:s for p,s in patch.plan(A).items()})
    src['render.rs']=i2.render(src['render.rs'])
    for name in ('mod.rs','render.rs','host.rs'):
        src[name]=i1.hooks_source(name,src[name],False)
    for rel,old,new in c03._edits():
        n=Path(rel).name
        if n in src: src[n]=patch._once(src[n],old,new)
    for rel,body in c03._appends():
        src[Path(rel).name]+=body
    assert src['lab218.rs'].count('pub(super) fn close_part(')==1
    assert src['lab218.rs'].count('pub(super) fn trial_closed(')==1
    assert src['mod.rs'].count('lab218::trial_closed();')==1
    assert patch.check_grace(src['trial.rs'])==800
    if not gp: return src
    if c03_path!=C03:
        # R6 adds two initializers after post. Demonstrate a compatibility
        # fixture only in this private module. No changes to C03 or G1.
        key='            post: make(d, &post, "vs", "fs", false)?,\n'
        extended=key+'            seq219: 0,\n            gen219: 0,\n'
        if extended in src['pipeline.rs']:
            try:
                g1.host_sources(src,g3=True,gc3=True)
            except ValueError as e:
                assert 'GP219 anchor count 0' in str(e) and 'post: make' in str(e)
                print('Original G1 correctly stops on R6 C03:',e)
                pairs=g1.host_edits()
                i,=[i for i,(n,x,y) in enumerate(pairs) if n=='pipeline.rs' and key in x]
                n,x,y=pairs[i]
                pairs[i]=(n,patch._once(x,key,extended),patch._once(y,key,extended))
                g1.host_edits=lambda:pairs
                out=g1.host_sources(src,g3=True,gc3=True)
                assert out['pipeline.rs'].count(extended)==1
                print('Private G1 string adapter for two new fields only, no installation')
                return out
    return g1.host_sources(src,g3=True,gc3=True)


def ordered(s,*tokens):
    prev=-1
    for token in tokens:
        prev=s.index(token,prev+1)


def check(c03_path=C03,compare=True,gp=True):
    v3=load(V3)
    prior=before(c03_path,gp)
    mod0=prior['mod.rs']
    trial=prior['trial.rs']
    alone=patch.finish_hook(mod0,trial)
    one='lab218::close_part("V1", v1_ok);'
    three='lab218::close_part("V3", valid);'
    end='lab218::trial_closed();'
    gate='Duration::from_millis(800)'
    assert alone.count(one)==alone.count(end)==1 and three not in alone
    ordered(alone,'if t.finished(now)','geometry::v219::finish();',one,'V219 closed valid={v1_ok}',end,'self.action(Action::Home);')
    for mutant in (mod0.replace(end,''),mod0.replace(end,end+end),mod0.replace(end,one+end),alone):
        reject(patch.finish_hook,mutant,trial)
        reject(v3.prepare,(prior|{'mod.rs':mutant}).__getitem__)
    for mutant in (trial.replace(gate,'Duration::from_millis(799)'),trial.replace(gate,'Duration::from_secs(1)'),
                   trial.replace('match self.flush() {','self.flush().unwrap(); match self.flush() {'),
                   trial.replace('if now.duration_since(*self.end.get_or_insert(now))','if false && now.duration_since(*self.end.get_or_insert(now))')):
        reject(patch.finish_hook,mod0,mutant)
        reject(v3.prepare,(prior|{'trial.rs':mutant}).__getitem__)
    assert patch.check_grace(trial.replace(gate,'Duration::from_millis(950)'))==950
    print(c03_path,'standalone and joint reject 4 endpoint and 4 grace mutants, V1 accepts 950')
    additions,edits=v3.prepare(prior.__getitem__)
    out=prior|additions|edits
    if c03_path!=C03:
        ordered(out['pipeline.rs'],'let mut p = Self::picked(lib, a,','p.seq219 = super::lab218::next_programs_seq();',
                'p.gen219 = super::lab218::build_gen();','Ok(p)')
        ordered(out['scene.rs'],'self.experiment218.seq = pipes.seq219;',
                'self.experiment218.gen = pipes.gen219;','super::lab218::note_use(&self.experiment218);')
        assert 'unexpected.is_empty()' in out['lab218.rs']
        print('R6 program generation assignments and use-site records retained, no inference from request')
    assert 'v3_vb.rs' not in out and 'v3_merge.rs' not in out
    reject(patch.finish_hook,out['mod.rs'],trial)
    reject(v3.hooks,out['mod.rs'],out['scene.rs'],out['render.rs'])
    if compare:
        for name,text in (edits|additions).items():
            path=V3/'full/VA'/patch.APPLE/name
            assert text==path.read_text(),name
        print('I2/I1 -> V1 -> C03 hooks -> G1 -> V3 source equal to R6 V3/VA',len(edits|additions),'files')
    motion=runpy.run_path(str(I2_SRC/'motion_patch.py'))['transform']
    out['trial.rs']=motion(prior['trial.rs'])
    assert motion(out['trial.rs'],True)==prior['trial.rs']
    mp=runpy.run_path(str(I2_SRC/'map_patch.py'))
    for rel in mp['FILES']:
        if rel==mp['HOST']: continue
        name=Path(rel).name
        raw=out[name]
        out[name]=mp['transform'](rel,raw)
        assert mp['transform'](rel,out[name],True)==raw
    print('Motion and map anchors and reverse transforms OK (in memory only)')
    mod,render,proof=out['mod.rs'],out['render.rs'],out['v3.rs']
    assert (mod+render).count(one)==(mod+render).count(three)==mod.count(end)==1
    ordered(mod,'if t.finished(now)','geometry::v219::finish();',one,'self.gpu.finalize_v3(v1_ok);','self.trial = None;',end,'self.action(Action::Home);')
    ordered(render,'let Some(targets) = Targets::new','self.abort_v3("render target allocation failed")',
            '// V1 target failure','t.interrupt();','self.failed = true;','return false;')
    ordered(render,'traffic219 = Some(t.nora_stats)','scene.receipt219.take()','self.layer.next_drawable()',
            't.nora_stats = previous;','scene.cancel_uploads(cmd);','scene.invalidate_shadows();',
            'self.abort_v3("drawable canceled before submission")','t.interrupt();','return false;',
            't.submitting(&self.submitted);','cmd.commit();','t.committed219();','t.diagnostic_finished(cmd);',
            'probe.finish(cmd,','receipt.commit()')
    ordered(render,'pub(super) fn finalize_v3','probe.publish(v1_ok)','V219 closed valid={valid}',three)
    ordered(proof,'fn publish(&mut self, v1_ok: bool)','!v1_ok','!self.evidence.complete()',
            'meta["lab"]["requested"] != "VO"','verify_final219(','close::join(','close::tail::publish(',
            'CLOSED.store(true')
    assert mod.count('geometry::v219::finish();')==render.count('V219 closed valid={valid}')==1
    assert all(x in out['v3_close.rs'] for x in [frames.HEADER,*frames.SCHEMAS.values()])
    assert 'std::fs::hard_link(&tmp, &dst)' in out['tail_io.rs']
    print('Abort before return, rollback before cancel, commit before tentative receipt, V1 -> V3 -> terminal order OK')
    assert 'EDGE_ENABLED: bool = false' in out['v219.rs']
    assert 'let words=unsafe{args.contents()' in v3.INDIRECT
    assert 'checked_mul(20)!=Some(at)' in v3.INDIRECT and '[ix.end-ix.start,1,ix.start,0,0]' in v3.INDIRECT
    assert 'proposal_executed' in (V3/'verify.py').read_text()
    assert 'append_port' in (V3/'v3_merge.rs').read_text()
    vb=(V3/'patch.py').read_text()
    assert 'self.vb.as_ref().is_some_and(|state| !state.complete())' in vb
    assert 'city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i, offset)?' in (V3/'v3_vb.rs').read_text()
    assert 'Duo start mode={mode} run={label} legs={}' in out['trial.rs']
    assert 'Duo done rows={} interrupted={}' in out['trial.rs']
    m=(V3/'mirror/mod.rs').read_text()
    assert 'cuts219(' not in m and 'witness_draw219(' not in m and 'mirror_original(' in m
    print('V3 optional interface source inspected only. No VB/VM/metal compilation or execution.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_joint.py')
    check()
    print('R6 C03 without GP')
    check(D/'jobs/01/R6/C03',False,False)
    print('R6 C03 with isolated G1 adapter')
    check(D/'jobs/01/R6/C03',False)
